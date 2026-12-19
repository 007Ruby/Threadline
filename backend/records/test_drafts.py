"""Drafts are private to their author; publishing is checked on the server and issues fixed, shared versions."""
import json
from datetime import date

import pytest
from django.utils import timezone

from conftest import api_client
from projects.models import MailboxConnection, ProjectMembership
from records import services
from records.drafts import PublishRefused, create_draft, publish, write_draft
from records.intake import receive_email
from records.models import DocumentVersion

pytestmark = pytest.mark.django_db
SECRET = "the gearbox service was postponed twice to keep lifting on programme"


class Writer:
    def __init__(self, data):
        self.data, self.inputs = data, []

    def complete(self, instructions, input):
        self.inputs.append(input)
        return json.dumps(self.data)

    def embed(self, texts):
        return [[0.0] * 1536 for _ in texts]


@pytest.fixture
def setup(project, user, colleague, monkeypatch):
    from types import SimpleNamespace
    from records import drafts

    monkeypatch.setattr(drafts, "contract_strategy", lambda provider: SimpleNamespace(passages=lambda p, q: []))
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    ProjectMembership.objects.create(project=project, user=colleague, role="member")
    event = services.create_event(user, project, title="Crane breakdown")
    report = services.create_manual_item(user, project, "TC-1 out of service", "The slewing gearbox failed on 9 December.", date(2026, 12, 9))
    services.file_item(user, report, [event])
    secret = services.create_manual_item(user, project, "TC-1 service record", f"Between us, {SECRET}.", date(2026, 12, 10))
    services.file_item(user, secret, [event], private=True)
    return SimpleNamespace(event=event, report=report, secret=secret)


def test_the_ai_writes_from_shared_records_and_keeps_only_real_citations(setup, user):
    provider = Writer({"title": "Crane claim", "body": "The gearbox failed [S1]. Also [S7]."})
    draft = write_draft(user, setup.event, "claim", provider)
    assert draft.body == "The gearbox failed [S1]. Also."
    assert draft.sources == {"S1": str(setup.report.pk)}
    assert "service record" not in provider.inputs[0] and SECRET not in provider.inputs[0]


def test_drafts_are_private_to_their_author(setup, project, user, colleague):
    draft = create_draft(user, setup.event, "rfi", "RFI on TC-1", "Please confirm [S1].", {"S1": str(setup.report.pk)})
    noor = api_client(colleague)
    base = f"/api/projects/{project.pk}"
    assert noor.get(f"{base}/events/{setup.event.pk}/drafts/").json() == []
    assert noor.get(f"{base}/drafts/{draft.pk}/").status_code == 404
    assert noor.patch(f"{base}/drafts/{draft.pk}/", {"body": "x"}, format="json").status_code == 404
    assert noor.post(f"{base}/drafts/{draft.pk}/publish/").status_code == 404
    assert "RFI on TC-1" not in str(noor.get(f"{base}/events/{setup.event.pk}/").json())


def test_publishing_refuses_text_copied_from_a_private_record(setup, user):
    draft = create_draft(user, setup.event, "claim", "Crane claim", f"The gearbox failed [S1]. In fact {SECRET}.", {"S1": str(setup.report.pk)})
    with pytest.raises(PublishRefused) as refused:
        publish(user, draft)
    assert "TC-1 service record" in str(refused.value) and "gearbox service was postponed" in str(refused.value)


def test_publishing_refuses_text_copied_from_an_unfiled_email(setup, project, user):
    box = MailboxConnection.objects.create(project=project, user=user, address="ruby@buildco.example", connected_at=timezone.now())
    receive_email(box, b"From: a@b.example\nSubject: Quote\nMessage-ID: <q@x>\n\nOur best and final price for the gearbox is AED 48,000 net of all discounts.")
    draft = create_draft(user, setup.event, "claim", "Crane claim", "The best and final price for the gearbox is AED 48,000 net of all discounts.")
    with pytest.raises(PublishRefused, match="Quote"):
        publish(user, draft)


def test_words_that_are_also_in_a_shared_record_are_allowed(setup, project, user):
    shared = services.create_manual_item(user, project, "Site note", f"Site note: {SECRET}.", date(2026, 12, 11))
    services.file_item(user, shared, [setup.event])
    draft = create_draft(user, setup.event, "claim", "Crane claim", f"As noted, {SECRET} [S1].", {"S1": str(shared.pk)})
    assert publish(user, draft).version == 1


def test_publishing_refuses_a_citation_of_a_record_that_is_not_shared(setup, user):
    draft = create_draft(user, setup.event, "claim", "Crane claim", "Service history [S1].", {"S1": str(setup.secret.pk)})
    with pytest.raises(PublishRefused, match=r"\[S1\] cites a record that isn't shared"):
        publish(user, draft)
    unknown = create_draft(user, setup.event, "claim", "Crane claim", "See [S4].", {})
    with pytest.raises(PublishRefused, match=r"\[S4\] doesn't point to a record"):
        publish(user, unknown)


def test_publishing_issues_fixed_shared_versions_on_the_event(setup, project, user, colleague):
    base = f"/api/projects/{project.pk}"
    ruby = api_client(user)
    made = ruby.post(f"{base}/events/{setup.event.pk}/drafts/", {"kind": "claim", "write": False, "title": "Crane claim"}, format="json").json()
    ruby.patch(f"{base}/drafts/{made['id']}/", {"body": "The gearbox failed [S1]."}, format="json")
    from records.models import Draft
    draft = Draft.objects.get(pk=made["id"])
    draft.sources = {"S1": str(setup.report.pk)}
    draft.save()
    assert ruby.post(f"{base}/drafts/{made['id']}/publish/").json()["published_version"] == 1
    ruby.patch(f"{base}/drafts/{made['id']}/", {"body": "The gearbox failed on 9 December [S1]."}, format="json")
    assert ruby.post(f"{base}/drafts/{made['id']}/publish/").json()["published_version"] == 2
    detail = api_client(colleague).get(f"{base}/events/{setup.event.pk}/").json()
    document = detail["published"][0]
    assert document["title"] == "Crane claim" and [v["version"] for v in document["versions"]] == [2, 1]
    assert document["versions"][1]["body"] == "The gearbox failed [S1]."
    assert document["versions"][0]["sources"]["S1"]["title"] == "TC-1 out of service"
    assert detail["has_published_claim"] is True
    assert any(e["title"] == "Crane claim" for e in detail["timeline"])
    version = DocumentVersion.objects.get(version=1)
    version.body = "changed"
    with pytest.raises(ValueError):
        version.save()


def test_a_cited_record_stays_shared_and_filed(setup, project, user):
    publish(user, create_draft(user, setup.event, "claim", "Crane claim", "Failed [S1].", {"S1": str(setup.report.pk)}))
    ruby = api_client(user)
    response = ruby.post(f"/api/projects/{project.pk}/items/{setup.report.pk}/privacy/", {"private": True}, format="json")
    assert response.status_code == 400 and "Crane claim v1" in response.json()["detail"]


def test_the_problems_are_shown_before_publishing(setup, project, user):
    draft = create_draft(user, setup.event, "claim", "Crane claim", f"Note: {SECRET}.")
    shown = api_client(user).get(f"/api/projects/{project.pk}/drafts/{draft.pk}/").json()
    assert any("TC-1 service record" in problem for problem in shown["problems"])
