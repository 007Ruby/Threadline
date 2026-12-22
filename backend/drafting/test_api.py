"""The drafting page's API: drafts are private, every action is checked, and uploads land where they belong."""
from types import SimpleNamespace

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from conftest import api_client
from drafting.conftest import Script
from drafting.test_writer import FIRST
from records.models import Item

pytestmark = pytest.mark.django_db


@pytest.fixture
def ruby(user):
    return api_client(user)


@pytest.fixture
def base(project):
    return f"/api/projects/{project.pk}"


@pytest.fixture
def written(site, ruby, base, script, django_capture_on_commit_callbacks):
    """Ruby starts a claim, and the AI writes it straight away."""
    script.provider = Script(FIRST)
    with django_capture_on_commit_callbacks(execute=True):
        body = ruby.post(f"{base}/events/{site.event.pk}/drafts/", {"kind": "claim"}, format="json").json()
    return ruby.get(f"{base}/drafts/{body['id']}/").json()


def test_a_draft_is_written_straight_away_and_shown_with_its_sources(written, site):
    assert written["status"] == "ready" and written["version"]["number"] == 1
    first = written["version"]["sections"][0]["sentences"][0]
    assert first == {"id": "S1", "text": "The slewing gearbox failed on 9 December.", "facts": ["F1"], "unsourced": False,
                     "from_comments": False, "rejected": False}
    assert written["facts"]["F1"]["record"] == {"id": str(site.external.pk), "title": "TC-1 gearbox", "event_id": str(site.event.pk)}
    assert written["facts"]["F2"]["internal"] is True and written["can_redraft"] is False


def test_rejecting_greys_its_sentences_and_enables_redraft(written, ruby, base):
    url = f"{base}/drafts/{written['id']}"
    body = ruby.post(f"{url}/facts/F2/", {"rejected": True}, format="json").json()
    assert body["facts"]["F2"]["rejected"] and body["can_redraft"]
    assert body["version"]["sections"][0]["sentences"][1]["rejected"] is True
    assert ruby.post(f"{url}/facts/F2/", {"rejected": False}, format="json").json()["can_redraft"] is False


def test_redraft_needs_a_change_and_keeps_earlier_versions(written, ruby, base, script, django_capture_on_commit_callbacks):
    url = f"{base}/drafts/{written['id']}"
    assert ruby.post(f"{url}/redraft/").status_code == 400
    ruby.post(f"{url}/comments/", {"text": "Add the standby cost."}, format="json")
    script.provider = Script({"replacements": {}, "additions": [], "facts": []})
    with django_capture_on_commit_callbacks(execute=True):
        assert ruby.post(f"{url}/redraft/").status_code == 200
    body = ruby.get(f"{url}/").json()
    assert body["versions"] == [1, 2] and body["comments"][0]["used"] is True
    assert ruby.get(f"{url}/?version=1").json()["version"]["number"] == 1


def test_a_comment_can_be_removed_until_a_version_uses_it(written, ruby, base):
    url = f"{base}/drafts/{written['id']}"
    body = ruby.post(f"{url}/comments/", {"text": "Typo"}, format="json").json()
    comment = body["comments"][0]["id"]
    assert body["can_redraft"]
    assert ruby.delete(f"{url}/comments/{comment}/").json()["can_redraft"] is False


def test_an_upload_on_an_event_becomes_a_shared_record_unless_kept_private(written, ruby, base, site, colleague):
    url = f"{base}/drafts/{written['id']}"
    ruby.post(f"{url}/uploads/", {"file": SimpleUploadedFile("Crane log.pdf", b"%PDF", "application/pdf")})
    ruby.post(f"{url}/uploads/", {"file": SimpleUploadedFile("Margins.pdf", b"%PDF", "application/pdf"), "keep_private": "true"})
    shared, private = Item.objects.get(title="Crane log.pdf"), Item.objects.get(title="Margins.pdf")
    assert shared.event_links.get().event == site.event and not shared.private and shared.attachments.count() == 1
    assert private.private
    timeline = [e["title"] for e in api_client(colleague).get(f"{base}/events/{site.event.pk}/").json()["timeline"]]
    assert "Crane log.pdf" in timeline and "Margins.pdf" not in timeline
    # Removing an unused upload deletes its record too.
    comment = next(c for c in ruby.get(f"{url}/").json()["comments"] if c["upload_name"] == "Crane log.pdf")
    ruby.delete(f"{url}/comments/{comment['id']}/")
    assert not Item.objects.filter(title="Crane log.pdf").exists()


def test_drafts_are_private_to_their_author(written, base, colleague, site):
    noor = api_client(colleague)
    url = f"{base}/drafts/{written['id']}"
    assert noor.get(f"{url}/").status_code == 404
    assert noor.post(f"{url}/facts/F1/", {"rejected": True}, format="json").status_code == 404
    assert noor.post(f"{url}/comments/", {"text": "x"}, format="json").status_code == 404
    assert noor.get(f"{base}/events/{site.event.pk}/drafts/").json() == []


def test_what_would_make_this_stronger_names_only_real_clauses(written, ruby, base, script, monkeypatch):
    from drafting import api

    clause = SimpleNamespace(chunk_id="00000000-0000-0000-0000-000000000001", part="General Conditions", heading="20.1 Claims", text="...")
    script.passages = [clause]
    reply = Script({"suggestions": [
        {"text": "File the crane's service records.", "why": "They show the cause.", "clause": "C1"},
        {"text": "Add the hire agreement.", "why": "It supports the rate.", "clause": "C9"},
    ]})
    monkeypatch.setattr(api, "get_provider", lambda: reply)
    body = ruby.post(f"{base}/drafts/{written['id']}/stronger/").json()
    items = body["stronger"]["items"]
    assert items[0]["clause"]["label"] == "General Conditions, 20.1 Claims" and items[1]["clause"] is None
    assert "never as a failure" in reply.prompts[0] and body["stronger"]["version"] == 1


def test_only_claims_and_rfis_start_on_an_event(site, ruby, base):
    assert ruby.post(f"{base}/events/{site.event.pk}/drafts/", {"kind": "response"}, format="json").status_code == 400


def test_a_clause_heading_that_repeats_its_part_is_named_once():
    from drafting.sources import clause_label

    assert clause_label("Contract Agreement", "Contract Agreement") == "Contract Agreement"
    assert clause_label("General Conditions", "20.1 Claims") == "General Conditions, 20.1 Claims"


def test_download_names_keep_dashes_and_single_spaces():
    from types import SimpleNamespace

    from drafting import export

    publication = SimpleNamespace(title="Claim: TC-1 out of service — slewing gearbox", number=2)
    publication.draft = SimpleNamespace(publications=SimpleNamespace(order_by=lambda field: SimpleNamespace(first=lambda: publication)))
    assert export.file_name(publication, "pdf") == "Claim TC-1 out of service - slewing gearbox - published version 2.pdf"
