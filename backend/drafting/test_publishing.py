"""Publishing: the server re-checks for private wording and unshared citations, and publishes only when confirmed."""
from datetime import date

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from audit.models import AuditLog
from conftest import api_client
from drafting.conftest import Script
from drafting.models import Draft
from drafting.services import set_rejected
from drafting.writer import write_version
from records import services
from records.services import CitedByPublished

pytestmark = pytest.mark.django_db
SECRET = "our internal estimate puts the crane repair at AED 95,000 and we may absorb it"


def claim(site, user, script, text="The slewing gearbox failed on 9 December."):
    script.provider = Script({
        "title": "Claim: TC-1", "sections": [{"heading": "", "sentences": [{"text": text, "facts": ["N1"]}, {"text": "Crews stood by.", "facts": ["N2"]}]}],
        "facts": [
            {"key": "N1", "statement": "Gearbox failed", "source": "R1", "quote": "slewing gearbox failed on 9 December"},
            {"key": "N2", "statement": "Standby", "source": "R2", "quote": "Two lifting crews were on standby for 3 days"},
        ],
    })
    draft = Draft.objects.create(project=site.event.project, kind="claim", event=site.event, author=user)
    write_version(str(draft.pk))
    return draft


@pytest.fixture
def secret(site, user):
    """A private record of Ruby's on the event, which the project can't see."""
    note = services.create_manual_item(user, site.event.project, "Cost note", SECRET, date(2026, 12, 14))
    services.file_item(user, note, [site.event], private=True)
    return note


def publish(user, draft, **body):
    return api_client(user).post(f"/api/projects/{draft.project_id}/drafts/{draft.pk}/publish/", body, format="json")


def test_a_clean_draft_publishes_as_a_fixed_copy(site, user, colleague, script):
    draft = claim(site, user, script)
    response = publish(user, draft)
    assert response.status_code == 201 and response.json()["number"] == 1
    body = api_client(colleague).get(f"/api/projects/{draft.project_id}/published/{response.json()['id']}/").json()
    assert body["sections"][0]["sentences"][0]["text"] == "The slewing gearbox failed on 9 December."
    assert body["facts"]["F1"]["record"]["title"] == "TC-1 gearbox" and body["draft_id"] is None
    # Redrafting later never changes what was published.
    set_rejected(user, draft.facts.get(key="F1"), True)
    script.provider = Script({"replacements": {"S1": [{"text": "Something else.", "facts": []}]}, "additions": [], "facts": []})
    write_version(str(draft.pk))
    again = api_client(colleague).get(f"/api/projects/{draft.project_id}/published/{response.json()['id']}/").json()
    assert again["sections"] == body["sections"]


def test_copied_private_wording_needs_confirmation_and_shows_exactly_what(site, user, script, secret):
    draft = claim(site, user, script, text=f"Note that {SECRET}.")
    response = publish(user, draft)
    assert response.status_code == 409
    warning = response.json()["warnings"]["private_wording"][0]
    assert warning["wording"] == SECRET and warning["item_title"] == "Cost note"
    assert response.json()["warnings"]["audience"]["label"] == "Everyone on Marina Heights"
    assert not draft.publications.exists()
    # A client claiming to have confirmed without saying so is still stopped: the server checks again.
    assert publish(user, draft, override="yes").status_code == 409
    assert publish(user, draft, override=True).status_code == 201
    assert draft.publications.get().overridden
    # Publishing the words never shares the record.
    secret.refresh_from_db()
    assert secret.private


def test_the_override_is_in_the_history_with_private_details_for_the_author_only(site, user, colleague, script, secret):
    draft = claim(site, user, script, text=f"Note that {SECRET}.")
    publish(user, draft, override=True)
    entry = AuditLog.objects.get(action="draft.published")
    assert entry.before_after["private_to"] == str(user.pk)
    mine = api_client(user).get(f"/api/projects/{draft.project_id}/drafts/{draft.pk}/history/").json()
    published = next(e for e in mine if e["action"] == "draft.published")
    assert published["private_details"]["private_wording"][0]["wording"] == SECRET
    # The history endpoint is the author's; for anyone else the draft doesn't exist.
    assert api_client(colleague).get(f"/api/projects/{draft.project_id}/drafts/{draft.pk}/history/").status_code == 404
    from drafting.publishing import history

    assert history(draft, colleague)[-1]["private_details"] is None


def test_a_cited_record_no_longer_shared_can_be_shared_or_loses_its_link(site, user, script):
    draft = claim(site, user, script)
    services.set_private(user, site.internal, True)
    warnings = publish(user, draft).json()["warnings"]
    assert warnings["unshared"] == [{"item_id": str(site.internal.pk), "item_title": "TC-1 standby", "can_share": True}]
    # Sharing it as part of publishing.
    assert publish(user, draft, share_items=[str(site.internal.pk)]).status_code == 201
    site.internal.refresh_from_db()
    assert not site.internal.private


def test_publishing_anyway_removes_the_link_and_keeps_the_sentence(site, user, script):
    draft = claim(site, user, script)
    services.set_private(user, site.internal, True)
    body = publish(user, draft, override=True).json()
    publication = draft.publications.get()
    assert "F2" not in publication.facts and str(site.internal.pk) not in map(str, publication.cited_items)
    assert body["sections"][0]["sentences"][1] == {"id": "S2", "text": "Crews stood by.", "facts": []}


def test_cited_records_stay_shared_once_published(site, user, script):
    publish(user, claim(site, user, script))
    with pytest.raises(CitedByPublished, match="Claim: TC-1"):
        services.set_private(user, site.external, True)


def test_pending_changes_must_be_redrafted_first(site, user, script):
    draft = claim(site, user, script)
    set_rejected(user, draft.facts.get(key="F2"), True)
    response = publish(user, draft)
    assert response.status_code == 400 and "Redraft first" in response.json()["detail"]


def test_a_response_is_shared_only_once_its_email_is_filed_and_shared(site, user, colleague, script):
    script.provider = Script({"title": "Re: TC-1", "sections": [{"heading": "", "sentences": [{"text": "Noted.", "facts": []}]}], "facts": []})
    draft = Draft.objects.create(project=site.event.project, kind="response", item=site.external, author=user)
    write_version(str(draft.pk))
    services.set_private(user, site.external, True)
    assert "File and share the email first" in publish(user, draft).json()["detail"]
    services.set_private(user, site.external, False)
    assert publish(user, draft).status_code == 201
    listed = api_client(colleague).get(f"/api/projects/{draft.project_id}/events/{site.event.pk}/published/").json()
    assert [p["title"] for p in listed] == ["Re: TC-1"] and listed[0]["kind"] == "response"


def test_the_sent_version_is_kept_as_a_shared_record(site, user, colleague, script):
    publication = publish(user, claim(site, user, script)).json()
    url = f"/api/projects/{site.event.project_id}/published/{publication['id']}/sent-version/"
    assert api_client(colleague).post(url, {"file": SimpleUploadedFile("Claim signed.pdf", b"%PDF")}).status_code == 400
    body = api_client(user).post(url, {"file": SimpleUploadedFile("Claim signed.pdf", b"%PDF")}).json()
    assert body["sent_version"]["title"] == "Sent version: Claim: TC-1"
    timeline = api_client(colleague).get(f"/api/projects/{site.event.project_id}/events/{site.event.pk}/").json()["timeline"]
    assert "Sent version: Claim: TC-1" in [e["title"] for e in timeline]


def test_a_published_draft_cant_be_deleted(site, user, script):
    draft = claim(site, user, script)
    publish(user, draft)
    assert api_client(user).delete(f"/api/projects/{draft.project_id}/drafts/{draft.pk}/").status_code == 400
