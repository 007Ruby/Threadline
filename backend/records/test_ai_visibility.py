"""Hard tests for the AI rule: an AI output may only use sources everyone who will see it can see.

Noor (colleague) keeps a private record and an unfiled email, each carrying a unique marker phrase. Every AI feature
whose output Ruby (user) or the whole project sees is run with a provider that records every prompt, and the marker
must appear in none of them, nor in any output. Noor's own chat may use her private record, and must flag it.
"""
import io
import json
import zipfile
from datetime import date
from types import SimpleNamespace

import pytest
from django.utils import timezone

from assistant import chat
from assistant.context import ContextBuilder
from assistant.models import ChatMessage, ChatThread
from conftest import api_client
from core.ai import FakeProvider
from projects.models import MailboxConnection, ProjectMembership
from records import claim_pack, due_dates, evidence, services, triage
from records.event_search import refresh_event_embeddings
from records.evidence import check_evidence, nudge_owners, nudges_for
from records.facts import find_facts
from records.intake import receive_email
from records.models import Event, Fact

pytestmark = pytest.mark.django_db
PRIVATE_MARK = "CANARY-PRIVATE-7F3A"
UNFILED_MARK = "CANARY-UNFILED-91BC"


class Recorder(FakeProvider):
    """Records every prompt and answers with a fixed reply."""

    def __init__(self, reply="Fake answer."):
        self.prompts, self.reply = [], reply

    def complete(self, instructions, input):
        self.prompts.append(instructions + "\n" + input)
        return self.reply(input) if callable(self.reply) else self.reply

    def embed(self, texts):
        self.prompts.extend(texts)
        return super().embed(texts)

    def leaked(self):
        return any(PRIVATE_MARK in p or UNFILED_MARK in p for p in self.prompts)


@pytest.fixture(autouse=True)
def no_contract_search(monkeypatch):
    # Contract passages are shared by everyone; these tests are about records.
    empty = SimpleNamespace(passages=lambda project, question: [])
    for module in (evidence, due_dates, claim_pack):
        monkeypatch.setattr(module, "contract_strategy", lambda provider: empty)
    monkeypatch.setattr("assistant.context.contract_strategy", lambda provider: empty)


@pytest.fixture
def team(project, user, colleague):
    ProjectMembership.objects.create(project=project, user=colleague, role="member")
    event = services.create_event(user, project, title="Groundwater at Building D", description="Dewatering needed.")
    shared = services.create_manual_item(user, project, "Site report", "Water at -4.2 m. See INV-2291.", date(2026, 11, 20))
    services.file_item(user, shared, [event])
    secret = services.create_manual_item(
        colleague, project, f"Pumping logs {PRIVATE_MARK}", f"Rate AED 1,950 a day. {PRIVATE_MARK}. Ref NCR-777.", date(2026, 12, 8),
    )
    services.file_item(colleague, secret, [event], private=True)
    Fact.objects.create(project=project, event=event, item=secret, kind="cost", label=f"Rate {PRIVATE_MARK}", value="AED 1,950", quote="AED 1,950")
    box = MailboxConnection.objects.create(project=project, user=colleague, address="noor@buildco.example", connected_at=timezone.now())
    unfiled, _ = receive_email(box, f"From: x@y.example\nSubject: Note {UNFILED_MARK}\nMessage-ID: <u1@x>\n\n{UNFILED_MARK}".encode())
    return SimpleNamespace(event=event, shared=shared, secret=secret, unfiled=unfiled)


def test_suggested_due_dates_never_read_private_or_unfiled_records(team, monkeypatch):
    clause = SimpleNamespace(part="General Conditions", heading="20.1", text="within 28 days", chunk_id="c1")
    monkeypatch.setattr(due_dates, "contract_strategy", lambda provider: SimpleNamespace(passages=lambda p, q: [clause]))
    provider = Recorder('{"due_dates": []}')
    due_dates.suggest_due_dates(team.event, provider)
    assert provider.prompts and not provider.leaked()


def test_the_shared_evidence_check_never_reads_them(team, user):
    provider = Recorder('{"summary": "ok", "needs": []}')
    check_evidence(user, team.event, provider)
    assert provider.prompts and not provider.leaked()


def test_a_colleagues_chat_never_reads_them(team, project, user):
    provider = Recorder()
    context = ContextBuilder(project, user, provider).build("What do we know about the groundwater?", [team.event.pk])
    assert "Site report" in context.text
    assert PRIVATE_MARK not in context.text and UNFILED_MARK not in context.text
    assert not any(source.private for source in context.sources.values())


def test_the_owners_chat_reads_them_and_marks_each_one_private(team, project, colleague):
    context = ContextBuilder(project, colleague, Recorder()).build("Groundwater?", [team.event.pk])
    assert PRIVATE_MARK in context.text and UNFILED_MARK in context.text
    marked = {s.label for s in context.sources.values() if s.private}
    assert any(PRIVATE_MARK in label for label in marked) and any(UNFILED_MARK in label for label in marked)
    line = next(line for line in context.text.splitlines() if f"Pumping logs {PRIVATE_MARK}" in line)
    assert "PRIVATE" in line


def test_a_cited_private_record_is_flagged_in_the_saved_answer(team, project, user, colleague):
    def cite_everything(prompt):
        keys = [line.split("]")[0][1:] for line in prompt.splitlines() if line.startswith("[I")]
        return "Here: " + " ".join(f"[{key}]" for key in keys)

    _, answer, _ = chat.ask(colleague, project, Recorder(cite_everything), "Groundwater?", event_ids=[team.event.pk])
    private = {c.label for c in answer.citations.filter(private=True)}
    assert any(PRIVATE_MARK in label for label in private) and answer.private_in_reach
    assert answer.citations.filter(private=False, label="Site report").exists()
    _, theirs, _ = chat.ask(user, project, Recorder(cite_everything), "Groundwater?", event_ids=[team.event.pk])
    assert not theirs.private_in_reach and not theirs.citations.filter(private=True).exists()
    assert PRIVATE_MARK not in theirs.content


def test_chat_api_sends_the_flags(team, project, colleague):
    client = api_client(colleague)
    thread = ChatThread.objects.create(project=project, user=colleague)
    answer = ChatMessage.objects.create(thread=thread, role="assistant", content="x [I1]", private_in_reach=True)
    answer.citations.create(company=project.company, key="I1", label="Pumping logs", excerpt="", item=team.secret, private=True)
    thread = client.get(f"/api/projects/{project.pk}/chats/{answer.thread_id}/").json()
    message = thread["messages"][0]
    assert message["private_in_reach"] is True and message["citations"][0]["private"] is True


def test_sorting_a_colleagues_email_never_uses_them(team, project, user):
    box = MailboxConnection.objects.create(project=project, user=user, address="ruby@buildco.example", connected_at=timezone.now())
    provider = Recorder('{"type": "not_relevant", "reason": "x", "confidence": 0.5}')
    item, _ = receive_email(box, b"From: a@b.example\nSubject: NCR-777 follow up\nMessage-ID: <r1@x>\n\nAbout NCR-777.")
    triage.suggest_placement(item, provider)
    # NCR-777 appears only in Noor's private record, so no reference suggestion may point there.
    suggestion = item.suggestions.order_by("-created_at").first()
    assert "NCR-777" not in (suggestion.reason or "")
    assert provider.prompts and not provider.leaked()


def test_a_claim_pack_never_contains_them(team, user, monkeypatch):
    from records.drafts import publish, write_draft

    # Noor writes and publishes the claim: even her draft reads shared records only.
    draft = write_draft(team.secret.owner, team.event, "claim", Recorder(lambda p: json.dumps(
        {"title": "Groundwater claim", "body": "Water was found [S1]."}
    )))
    publish(team.secret.owner, draft)
    provider = Recorder()
    monkeypatch.setattr(claim_pack, "get_provider", lambda: provider)
    content, _ = claim_pack.build_claim_pack(user, team.event)
    pack = zipfile.ZipFile(io.BytesIO(content))
    names = " ".join(pack.namelist())
    everything = names + " ".join(pack.read(name).decode("latin-1") for name in pack.namelist())
    assert "Site report" in names
    assert PRIVATE_MARK not in everything and "Pumping logs" not in everything
    assert not provider.leaked()


def test_drafts_read_shared_records_only_even_for_the_owner_of_private_ones(team, colleague):
    from records.drafts import write_draft

    provider = Recorder('{"title": "Claim", "body": "x"}')
    write_draft(colleague, team.event, "claim", provider)
    assert provider.prompts and not provider.leaked()


def test_a_chat_skill_reads_shared_records_only_even_in_the_owners_chat(team, project, colleague):
    provider = Recorder("Draft RFI [I1].")
    chat.ask(colleague, project, provider, "Draft an RFI", skill_key="rfi", event_ids=[team.event.pk])
    assert not provider.leaked()


def test_find_facts_reads_only_what_the_asker_can_see(team, user):
    provider = Recorder('{"facts": []}')
    find_facts(team.event, provider, user)
    assert not provider.leaked()


def test_event_search_vectors_never_include_private_titles(team, project):
    Event.objects.update(embedding=None, embedding_source_hash="")
    provider = Recorder()
    refresh_event_embeddings(project, provider)
    assert provider.prompts and not provider.leaked()


def test_a_nudge_reaches_only_the_owner_of_the_private_record(team, project, user, colleague, manager_api):
    check = check_evidence(user, team.event, Recorder(json.dumps({"needs": [
        {"need": "Daily pumping records", "status": "missing", "why": "None filed."},
    ]})))
    owner_prompts = Recorder('{"matches": [{"gap": "G1", "record": "P1"}]}')
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(evidence, "get_provider", lambda: owner_prompts)
        nudge_owners(str(check.pk))
    # The nudge prompt is Noor's alone: her private record and the shared gaps.
    assert len(owner_prompts.prompts) == 1 and PRIVATE_MARK in owner_prompts.prompts[0]
    assert UNFILED_MARK not in owner_prompts.prompts[0]
    assert nudges_for(team.event, user) == []
    assert [n["need"] for n in nudges_for(team.event, colleague)] == ["Daily pumping records"]
    detail = manager_api.get(f"/api/projects/{project.pk}/events/{team.event.pk}/").json()
    assert detail["evidence_nudges"] == [] and PRIVATE_MARK not in json.dumps(detail)
    noor_detail = api_client(colleague).get(f"/api/projects/{project.pk}/events/{team.event.pk}/").json()
    assert noor_detail["evidence_nudges"][0]["item_title"].startswith("Pumping logs")
    # Once shared, the record no longer needs a nudge.
    services.set_private(colleague, team.secret, False)
    assert nudges_for(team.event, colleague) == []
