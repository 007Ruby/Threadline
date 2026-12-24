"""Email responses: who may draft them, and what the AI may read for unfiled, shared and private emails."""
from types import SimpleNamespace

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from conftest import api_client
from drafting import responses
from drafting.conftest import Script
from drafting.models import Draft
from drafting.services import add_upload
from drafting.writer import write_version
from records import services
from records.intake import receive_email

pytestmark = pytest.mark.django_db
REPLY = {"title": "Re: TC-1", "sections": [{"heading": "", "sentences": [{"text": "Noted.", "facts": []}]}], "facts": [], "follow_up": True}


@pytest.fixture
def emails(site, user, monkeypatch):
    """A query that replies to Ruby's earlier email, plus another private email of Ruby's that must never be read."""
    earlier, _ = receive_email(site.box, b"From: ruby@buildco.example\nTo: eng@engineer.example\nSubject: TC-1 notice\nMessage-ID: <e1@x>\nDate: Tue, 15 Dec 2026 08:00:00 +0400\n\nWe notify a delay from the TC-1 breakdown.")
    query, _ = receive_email(site.box, b"From: eng@engineer.example\nTo: ruby@buildco.example\nSubject: Re: TC-1 notice\nMessage-ID: <q1@x>\nIn-Reply-To: <e1@x>\nDate: Wed, 16 Dec 2026 08:00:00 +0400\n\nPlease send the crane hire agreement.")
    other, _ = receive_email(site.box, b"From: bank@bank.example\nTo: ruby@buildco.example\nSubject: Facility\nMessage-ID: <o1@x>\nDate: Wed, 16 Dec 2026 09:00:00 +0400\n\nOTHER-PRIVATE-EMAIL")
    related = []
    monkeypatch.setattr(responses, "similar_events", lambda project, question, provider, limit: related)
    return SimpleNamespace(earlier=earlier, query=query, other=other, related=related)


def respond(user, item, script):
    script.provider = Script(REPLY)
    draft = Draft.objects.create(project=item.project, kind="response", item=item, author=user)
    write_version(str(draft.pk))
    draft.refresh_from_db()
    return draft, script.provider.prompts[0]


def test_an_unfiled_email_reads_its_thread_and_possibly_related_events(emails, site, user, script):
    emails.related.append(site.event)
    draft, prompt = respond(user, emails.query, script)
    assert "Please send the crane hire agreement" in prompt and "We notify a delay" in prompt  # The email and its thread.
    assert "slewing gearbox failed" in prompt  # The related event's shared records.
    assert "isn't confirmed" in prompt and "Crane breakdown" in prompt
    assert "OTHER-PRIVATE-EMAIL" not in prompt
    assert draft.current().note == responses.UNFILED_NOTE and draft.follow_up_suggested


def test_a_filed_shared_email_reads_its_events_shared_records(emails, site, user, script):
    services.file_item(user, emails.query, [site.event])
    draft, prompt = respond(user, emails.query, script)
    assert "slewing gearbox failed" in prompt and "Filed under: Crane breakdown" in prompt
    assert "We notify a delay" not in prompt and "OTHER-PRIVATE-EMAIL" not in prompt
    assert draft.current().note == ""


def test_a_filed_private_email_reads_itself_and_says_what_it_left_out(emails, site, user, script):
    services.file_item(user, emails.query, [site.event], private=True)
    draft, prompt = respond(user, emails.query, script)
    assert "Please send the crane hire agreement" in prompt and "slewing gearbox failed" in prompt
    assert "OTHER-PRIVATE-EMAIL" not in prompt
    assert draft.current().note == responses.PRIVATE_NOTE


def test_an_upload_to_an_unfiled_email_stays_with_it_and_is_read(emails, user, script):
    draft = Draft.objects.create(project=emails.query.project, kind="response", item=emails.query, author=user, status="ready")  # Not being written, so files can be added.
    add_upload(user, draft, SimpleUploadedFile("hire.txt", b"Hire rate AED 4,200 a day.", "text/plain"))
    assert emails.query.attachments.filter(filename="hire.txt").exists()
    script.provider = Script(REPLY)
    write_version(str(draft.pk))
    assert "Hire rate AED 4,200 a day." in script.provider.prompts[0]


def test_only_the_owner_responds_and_never_to_phishing(emails, project, user, colleague, site, script, django_capture_on_commit_callbacks):
    url = f"/api/projects/{project.pk}/items/{emails.query.pk}/responses/"
    script.provider = Script(REPLY)
    with django_capture_on_commit_callbacks(execute=True):
        body = api_client(user).post(url).json()
    assert body["kind"] == "response" and body["item"]["events"] == []
    assert api_client(user).get(url).json()[0]["id"] == body["id"]
    services.file_item(user, emails.query, [site.event])
    assert api_client(colleague).post(url).status_code == 404
    emails.query.suspicious_reason = "The sender's address doesn't match its name."
    emails.query.save()
    response = api_client(user).post(url)
    assert response.status_code == 400 and "phishing" in response.json()["detail"]


def test_a_sent_email_can_get_a_follow_up(emails, project, user):
    response = api_client(user).post(f"/api/projects/{project.pk}/items/{emails.earlier.pk}/responses/")
    assert response.status_code == 201


def test_mark_as_follow_up_and_the_response_shows_on_the_event_once_filed(emails, project, user, site):
    client = api_client(user)
    draft = client.post(f"/api/projects/{project.pk}/items/{emails.query.pk}/responses/").json()
    url = f"/api/projects/{project.pk}/drafts/{draft['id']}/"
    assert client.patch(url, {"follow_up": True}, format="json").json()["follow_up"] is True
    on_event = f"/api/projects/{project.pk}/events/{site.event.pk}/drafts/"
    assert client.get(on_event).json() == []
    services.file_item(user, emails.query, [site.event])
    listed = client.get(on_event).json()
    assert [d["id"] for d in listed] == [draft["id"]] and listed[0]["follow_up"] is True


def test_claims_cant_be_marked_as_follow_ups(site, project, user):
    claim = Draft.objects.create(project=project, kind="claim", event=site.event, author=user)
    assert api_client(user).patch(f"/api/projects/{project.pk}/drafts/{claim.pk}/", {"follow_up": True}, format="json").status_code == 400
