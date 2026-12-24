"""Hard tests for the AI rule: an AI output may only use sources everyone who will see it can see.

Noor (colleague) keeps a private record and an unfiled email, each carrying a unique marker phrase. Every AI feature
whose output Ruby (user) or the whole project sees is run with a provider that records every prompt, and the marker
must appear in none of them, nor in any output. Noor's own chat may use her private record, and must flag it.
"""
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
from records import due_dates, services, triage
from records.event_search import refresh_event_embeddings
from records.intake import receive_email
from records.models import Event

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
    monkeypatch.setattr(due_dates, "contract_strategy", lambda provider: empty)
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
    box = MailboxConnection.objects.create(project=project, user=colleague, address="noor@buildco.example", connected_at=timezone.now())
    unfiled, _ = receive_email(box, f"From: x@y.example\nSubject: Note {UNFILED_MARK}\nMessage-ID: <u1@x>\n\n{UNFILED_MARK}".encode())
    return SimpleNamespace(event=event, shared=shared, secret=secret, unfiled=unfiled)


def test_suggested_due_dates_never_read_private_or_unfiled_records(team, monkeypatch):
    clause = SimpleNamespace(part="General Conditions", heading="20.1", text="within 28 days", chunk_id="c1")
    monkeypatch.setattr(due_dates, "contract_strategy", lambda provider: SimpleNamespace(passages=lambda p, q: [clause]))
    provider = Recorder('{"due_dates": []}')
    due_dates.suggest_due_dates(team.event, provider)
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

    _, answer = chat.ask(colleague, project, Recorder(cite_everything), "Groundwater?", event_ids=[team.event.pk])
    private = {c.label for c in answer.citations.filter(private=True)}
    assert any(PRIVATE_MARK in label for label in private) and answer.private_in_reach
    assert answer.citations.filter(private=False, label="Site report").exists()
    _, theirs = chat.ask(user, project, Recorder(cite_everything), "Groundwater?", event_ids=[team.event.pk])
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


def test_event_search_vectors_never_include_private_titles(team, project):
    Event.objects.update(embedding=None, embedding_source_hash="")
    provider = Recorder()
    refresh_event_embeddings(project, provider)
    assert provider.prompts and not provider.leaked()


@pytest.mark.parametrize("kind", ["claim", "rfi"])
def test_claims_and_rfis_only_read_shared_records_even_for_the_private_records_owner(team, project, colleague, monkeypatch, kind):
    from drafting import sources, writer
    from drafting.models import Draft

    monkeypatch.setattr(sources, "contract_strategy", lambda provider: SimpleNamespace(passages=lambda p, q: []))
    provider = Recorder('{"title": "Draft", "sections": [], "facts": []}')
    monkeypatch.setattr(writer, "get_provider", lambda: provider)
    draft = Draft.objects.create(project=project, kind=kind, event=team.event, author=colleague)
    writer.write_version(str(draft.pk))
    assert "Water at -4.2 m" in provider.prompts[0] and not provider.leaked()


def test_what_would_make_this_stronger_never_reads_them(team, project, colleague, monkeypatch):
    from drafting import sources
    from drafting.models import Draft
    from drafting.stronger import suggest

    monkeypatch.setattr(sources, "contract_strategy", lambda provider: SimpleNamespace(passages=lambda p, q: []))
    provider = Recorder('{"suggestions": []}')
    suggest(Draft.objects.create(project=project, kind="claim", event=team.event, author=colleague), provider)
    assert provider.prompts and not provider.leaked()


def test_an_upload_kept_private_is_never_read_by_the_draft(team, project, user, monkeypatch):
    from django.core.files.uploadedfile import SimpleUploadedFile

    from drafting import services as drafting, sources, writer
    from drafting.models import Draft

    monkeypatch.setattr(sources, "contract_strategy", lambda provider: SimpleNamespace(passages=lambda p, q: []))
    draft = Draft.objects.create(project=project, kind="claim", event=team.event, author=user, status="ready")  # Not being written, so files can be added.
    drafting.add_upload(user, draft, SimpleUploadedFile(f"Notes {PRIVATE_MARK}.txt", PRIVATE_MARK.encode(), "text/plain"), keep_private=True)
    drafting.add_comment(user, draft, "Mention the pump hire.")
    provider = Recorder('{"title": "Draft", "sections": [], "facts": []}')
    monkeypatch.setattr(writer, "get_provider", lambda: provider)
    writer.write_version(str(draft.pk))
    assert "Mention the pump hire." in provider.prompts[0] and not provider.leaked()


@pytest.mark.parametrize("filing", ["unfiled", "shared", "private"])
def test_a_response_never_reads_the_owners_other_private_items(team, project, colleague, monkeypatch, filing):
    from drafting import responses, sources, writer
    from drafting.models import Draft

    monkeypatch.setattr(sources, "contract_strategy", lambda provider: SimpleNamespace(passages=lambda p, q: []))
    monkeypatch.setattr(responses, "similar_events", lambda project, question, provider, limit: [team.event])
    box = MailboxConnection.objects.get(user=colleague)
    email, _ = receive_email(box, b"From: eng@engineer.example\nSubject: Pumping rate\nMessage-ID: <r1@x>\n\nConfirm the dewatering rate.")
    if filing != "unfiled":
        services.file_item(colleague, email, [team.event], private=filing == "private")
    provider = Recorder('{"title": "Re", "sections": [], "facts": []}')
    monkeypatch.setattr(writer, "get_provider", lambda: provider)
    writer.write_version(str(Draft.objects.create(project=project, kind="response", item=email, author=colleague).pk))
    # Noor's own private record and unfiled email stay out, even though they're hers; the shared record comes in.
    assert "Confirm the dewatering rate." in provider.prompts[0] and "Water at -4.2 m" in provider.prompts[0]
    assert not provider.leaked()


def test_private_wording_pasted_into_a_comment_is_caught_before_publishing(team, project, colleague, monkeypatch):
    from drafting import publishing, sources, writer
    from drafting.models import Draft
    from drafting.services import add_comment

    monkeypatch.setattr(sources, "contract_strategy", lambda provider: SimpleNamespace(passages=lambda p, q: []))
    draft = Draft.objects.create(project=project, kind="claim", event=team.event, author=colleague, status="ready")  # Not being written, so comments can be added.
    add_comment(colleague, draft, f"Add this: Rate AED 1,950 a day. {PRIVATE_MARK}. Ref NCR-777.")
    echo = Recorder(lambda prompt: '{"title": "Claim", "sections": [{"heading": "", "sentences": [{"text": "Rate AED 1,950 a day. %s. Ref NCR-777.", "facts": []}]}], "facts": []}' % PRIVATE_MARK)
    monkeypatch.setattr(writer, "get_provider", lambda: echo)
    writer.write_version(str(draft.pk))
    with pytest.raises(publishing.NeedsConfirmation) as caught:
        publishing.publish(colleague, draft)
    assert PRIVATE_MARK in caught.value.warnings["private_wording"][0]["wording"]
    assert not draft.publications.exists()


def test_the_claim_pdf_leaves_out_a_cited_record_made_private_before_publishing(team, project, colleague, monkeypatch):
    from io import BytesIO

    from pypdf import PdfReader

    from drafting import export, publishing, sources, writer
    from drafting.models import Draft

    monkeypatch.setattr(sources, "contract_strategy", lambda provider: SimpleNamespace(passages=lambda p, q: []))
    log = services.create_manual_item(colleague, project, "Pump log", f"Pump P2 ran 20 hours. {PRIVATE_MARK} margin note.", date(2026, 12, 9))
    services.file_item(colleague, log, [team.event])
    monkeypatch.setattr(writer, "get_provider", lambda: Recorder(lambda prompt: (
        '{"title": "Claim", "sections": [{"heading": "", "sentences": [{"text": "The pump ran 20 hours.", "facts": ["N1"]}]}],'
        ' "facts": [{"key": "N1", "statement": "Pump hours", "source": "R2", "quote": "Pump P2 ran 20 hours"}]}'
    )))
    draft = Draft.objects.create(project=project, kind="claim", event=team.event, author=colleague)
    writer.write_version(str(draft.pk))
    assert draft.facts.get().item == log
    services.set_private(colleague, log, True)
    publication = publishing.publish(colleague, draft, override=True)
    text = " ".join(page.extract_text() or "" for page in PdfReader(BytesIO(export.build_pdf(publication))).pages)
    assert "The pump ran 20 hours." in text and PRIVATE_MARK not in text and "Pump log" not in text
