"""Approving internal content: checked by the server on every download and copy, remembered per version, audited."""
import pytest

from audit.models import AuditLog
from conftest import api_client
from drafting.approval import approval_needed
from drafting.conftest import Script
from drafting.models import Draft
from drafting.publishing import publish
from drafting.test_writer import FIRST
from drafting.writer import write_version
from records.attachments import store_attachments

pytestmark = pytest.mark.django_db
QUESTION = "These facts come from internal emails or notes. Do you approve using them here?"


@pytest.fixture
def claim(site, user, script):
    """A claim citing CraneServ's external email (F1) and the site team's internal email (F2), with a photo on it."""
    store_attachments(site.internal, [("Standby crews.jpg", "image/jpeg", b"\xff\xd8\xff")])
    script.provider = Script(FIRST)
    draft = Draft.objects.create(project=site.event.project, kind="claim", event=site.event, author=user)
    write_version(str(draft.pk))
    draft.refresh_from_db()
    return draft


def urls(draft):
    base = f"/api/projects/{draft.project_id}"
    return {"approval": f"{base}/drafts/{draft.pk}/approval/", "copy": f"{base}/drafts/{draft.pk}/copy/"}


def test_the_popup_lists_internal_facts_and_their_files(claim, user):
    body = api_client(user).get(urls(claim)["approval"]).json()
    assert body["needed"] and not body["approved"]
    assert [f["key"] for f in body["facts"]] == ["F2"] and body["facts"][0]["record"] == "TC-1 standby"
    assert [f["filename"] for f in body["files"]] == ["Standby crews.jpg"]


def test_copying_waits_for_approval_and_then_gives_the_text(claim, user):
    client = api_client(user)
    refused = client.get(urls(claim)["copy"])
    assert refused.status_code == 409 and refused.json()["detail"] == QUESTION
    assert refused.json()["approval"]["facts"][0]["key"] == "F2"
    client.post(urls(claim)["approval"], {"facts": ["F2"], "files": []}, format="json")
    copied = client.get(urls(claim)["copy"])
    assert copied.status_code == 200 and copied.json()["text"].startswith("Facts\nThe slewing gearbox failed on 9 December.")


def test_unticking_a_fact_rejects_it_so_the_author_redrafts(claim, user):
    client = api_client(user)
    body = client.post(urls(claim)["approval"], {"facts": [], "files": []}, format="json").json()
    assert body["rejected"] == ["F2"] and not body["approved"]
    assert claim.facts.get(key="F2").rejected
    assert client.get(urls(claim)["copy"]).status_code == 409
    assert client.get(f"/api/projects/{claim.project_id}/drafts/{claim.pk}/").json()["can_redraft"]


def test_approval_is_remembered_for_that_version_only(claim, user, script):
    from drafting.services import add_comment

    client = api_client(user)
    client.post(urls(claim)["approval"], {"facts": ["F2"], "files": []}, format="json")
    assert approval_needed(claim.current())["approved"]
    add_comment(user, claim, "Mention the hire.")
    script.provider = Script({"replacements": {}, "additions": [], "facts": []})
    write_version(str(claim.pk))
    claim.refresh_from_db()
    assert not approval_needed(claim.current())["approved"]  # A new version asks again.


def test_approval_and_picked_files_are_audited(claim, user):
    photo = claim.facts.get(key="F2").item.attachments.get()
    api_client(user).post(urls(claim)["approval"], {"facts": ["F2"], "files": [str(photo.pk), "00000000-0000-0000-0000-000000000000"]}, format="json")
    entry = AuditLog.objects.get(action="draft.internal_approved")
    assert entry.before_after["facts"] == ["F2"] and entry.before_after["appendix_files"] == [str(photo.pk)]
    assert approval_needed(claim.current())["appendix_files"] == [str(photo.pk)]


def test_the_claim_download_is_refused_until_approved(claim, user, colleague):
    publication = publish(user, claim)
    url = f"/api/projects/{claim.project_id}/published/{publication.pk}/download/"
    response = api_client(colleague).get(url)
    assert response.status_code == 409 and response.json()["approval"]["facts"][0]["key"] == "F2"
    # A colleague can't reject the author's facts, but the author's approval covers everyone.
    approval_url = f"/api/projects/{claim.project_id}/published/{publication.pk}/approval/"
    assert api_client(colleague).post(approval_url, {"facts": []}, format="json").status_code == 400
    api_client(user).post(approval_url, {"facts": ["F2"]}, format="json")
    assert api_client(colleague).get(url).status_code == 200


def test_a_draft_using_no_internal_content_needs_no_approval(site, user, script):
    script.provider = Script({
        "title": "Claim", "sections": [{"heading": "", "sentences": [{"text": "The gearbox failed.", "facts": ["N1"]}]}],
        "facts": [{"key": "N1", "statement": "Gearbox failed", "source": "R1", "quote": "slewing gearbox failed on 9 December"}],
    })
    draft = Draft.objects.create(project=site.event.project, kind="response", item=site.external, author=user)
    write_version(str(draft.pk))
    assert api_client(user).get(urls(draft)["copy"]).status_code == 200
