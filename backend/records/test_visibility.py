"""Hard tests for who sees what. Ruby (user) owns the items; Noor (colleague) is a member of the same project.

Each test checks every place an item could surface for the colleague, so a private or unfiled item can't leak
through a list, a count, a reference, a detail page, a download, a fact, a source or the Bin.
"""
from datetime import date

import pytest
from django.core.files.base import ContentFile
from django.utils import timezone

from conftest import api_client
from projects.models import MailboxConnection, ProjectMembership
from records import services, visibility
from records.evidence import latest_check
from records.intake import receive_email
from records.models import Attachment, EvidenceCheck, Fact

pytestmark = pytest.mark.django_db
SECRET = "Gearbox service postponed twice"


@pytest.fixture
def ruby(manager_api):
    return manager_api


@pytest.fixture
def noor(project, colleague):
    ProjectMembership.objects.create(project=project, user=colleague, role="member")
    return api_client(colleague)


@pytest.fixture
def base(project):
    return f"/api/projects/{project.pk}"


@pytest.fixture
def event(project, user):
    return services.create_event(user, project, title="Crane breakdown")


@pytest.fixture
def item(project, user):
    """Ruby's record, with a reference, an attachment and a fact."""
    found = services.create_manual_item(user, project, SECRET, "See NCR-014. Service cost AED 9,000.", date(2026, 12, 10))
    attachment = Attachment(item=found, filename="service.pdf", sha256="x", content_type="application/pdf", size=4)
    attachment.file.save("service.pdf", ContentFile(b"%PDF"), save=True)
    return found


def add_fact(project, event, item):
    return Fact.objects.create(project=project, event=event, item=item, kind="cost", label="Service", value="AED 9,000", quote="AED 9,000")


def everything_noor_sees(noor, base, event, item):
    """Every view a colleague has, as text, plus the status of opening the item directly."""
    detail = noor.get(f"{base}/events/{event.pk}/").json()
    views = [
        noor.get(f"{base}/items/").json(), noor.get(f"{base}/events/").json(), detail,
        noor.get(f"{base}/bin/").json(), noor.get(f"{base}/calendar/?month=2026-12").json(), noor.get(f"{base}/brief/").json(),
    ]
    return str(views), detail, noor.get(f"{base}/items/{item.pk}/").status_code


def test_an_unfiled_item_is_invisible_to_colleagues(ruby, noor, base, event, item):
    text, detail, status = everything_noor_sees(noor, base, event, item)
    assert SECRET not in text and status == 404
    file_id = item.attachments.get().pk
    assert noor.get(f"{base}/items/{item.pk}/attachments/{file_id}/").status_code == 404
    # The owner sees it in their own inbox.
    assert [i["title"] for i in ruby.get(f"{base}/items/").json()] == [SECRET]


def test_filing_shares_with_colleagues_on_the_event_but_not_in_their_inbox(ruby, noor, base, project, event, item):
    add_fact(project, event, item)
    ruby.post(f"{base}/items/{item.pk}/link/", {"event_ids": [str(event.pk)]}, format="json")
    detail = noor.get(f"{base}/events/{event.pk}/").json()
    assert [e["title"] for e in detail["timeline"]] == [SECRET]
    assert detail["timeline"][0]["mine"] is False and detail["timeline"][0]["private"] is False
    assert detail["references"] == ["NCR-014"] and [f["label"] for f in detail["facts"]] == ["Service"]
    assert noor.get(f"{base}/events/").json()[0]["item_count"] == 1
    assert noor.get(f"{base}/items/").json() == []
    assert noor.get(f"{base}/items/{item.pk}/").json()["mine"] is False
    file_id = item.attachments.get().pk
    assert noor.get(f"{base}/items/{item.pk}/attachments/{file_id}/").status_code == 200


def test_a_private_item_leaves_no_trace_for_colleagues(ruby, noor, base, project, event, item):
    add_fact(project, event, item)
    ruby.post(f"{base}/items/{item.pk}/link/", {"event_ids": [str(event.pk)], "private": True}, format="json")
    text, detail, status = everything_noor_sees(noor, base, event, item)
    assert SECRET not in text and "NCR-014" not in text and "AED 9,000" not in text
    assert detail["timeline"] == [] and detail["facts"] == [] and detail["references"] == []
    assert noor.get(f"{base}/events/").json()[0]["item_count"] == 0
    assert status == 404
    file_id = item.attachments.get().pk
    assert noor.get(f"{base}/items/{item.pk}/attachments/{file_id}/").status_code == 404
    # The owner still sees it on the event, marked private.
    mine = ruby.get(f"{base}/events/{event.pk}/").json()
    assert mine["timeline"][0]["private"] is True and mine["timeline"][0]["mine"] is True
    assert mine["facts"][0]["private"] is True


def test_only_the_owner_changes_where_a_shared_item_is_filed_or_who_sees_it(ruby, noor, base, project, user, event, item):
    other = services.create_event(user, project, title="Programme")
    ruby.post(f"{base}/items/{item.pk}/link/", {"event_ids": [str(event.pk)]}, format="json")
    url = f"{base}/items/{item.pk}"
    assert noor.post(f"{url}/link/", {"event_ids": [str(other.pk)]}, format="json").status_code == 403
    assert noor.post(f"{url}/unlink/", {}, format="json").status_code == 403
    assert noor.post(f"{url}/privacy/", {"private": True}, format="json").status_code == 403
    assert noor.post(f"{url}/not-relevant/", {}, format="json").status_code == 403
    assert noor.delete(f"{url}/").status_code == 403


def test_privacy_can_be_switched_and_unfiling_makes_an_item_private_again(ruby, noor, base, event, item):
    url = f"{base}/items/{item.pk}"
    ruby.post(f"{url}/link/", {"event_ids": [str(event.pk)]}, format="json")
    assert ruby.post(f"{url}/privacy/", {"private": True}, format="json").json()["private"] is True
    assert noor.get(f"{url}/").status_code == 404
    ruby.post(f"{url}/privacy/", {"private": False}, format="json")
    assert noor.get(f"{url}/").status_code == 200
    ruby.post(f"{url}/unlink/", {}, format="json")
    assert noor.get(f"{url}/").status_code == 404


def test_published_work_stops_an_item_being_hidden_or_unfiled(ruby, base, event, item, monkeypatch):
    url = f"{base}/items/{item.pk}"
    ruby.post(f"{url}/link/", {"event_ids": [str(event.pk)]}, format="json")
    monkeypatch.setattr(visibility, "published_uses", lambda found: ["Groundwater claim v1"])
    for response in (
        ruby.post(f"{url}/privacy/", {"private": True}, format="json"),
        ruby.post(f"{url}/unlink/", {}, format="json"),
        ruby.post(f"{url}/not-relevant/", {}, format="json"),
        ruby.post(f"{url}/link/", {"event_ids": [str(event.pk)], "private": True}, format="json"),
    ):
        assert response.status_code == 400 and "Groundwater claim v1" in response.json()["detail"]
    assert ruby.get(f"{url}/").json()["private"] is False


def test_a_private_fact_is_the_owners_alone_and_needs_sharing_before_confirming(ruby, noor, base, project, event, item):
    fact = add_fact(project, event, item)
    ruby.post(f"{base}/items/{item.pk}/link/", {"event_ids": [str(event.pk)], "private": True}, format="json")
    assert noor.post(f"{base}/facts/{fact.pk}/", {"status": "dismissed"}, format="json").status_code == 404
    assert ruby.post(f"{base}/facts/{fact.pk}/", {"status": "confirmed"}, format="json").status_code == 400
    assert ruby.post(f"{base}/facts/{fact.pk}/", {"status": "dismissed"}, format="json").status_code == 200


def test_shared_due_dates_start_only_from_shared_records(ruby, base, event, item):
    ruby.post(f"{base}/items/{item.pk}/link/", {"event_ids": [str(event.pk)], "private": True}, format="json")
    data = {"action": "Notice", "start_date": "2026-12-10", "period_days": 28, "source_item_id": str(item.pk)}
    assert ruby.post(f"{base}/events/{event.pk}/deadlines/", data, format="json").status_code == 400


def test_the_evidence_check_never_names_a_private_record(project, user, colleague, event, item):
    services.file_item(user, item, [event], private=True)
    EvidenceCheck.objects.create(project=project, event=event, needs=[
        {"need": "Service records", "status": "on_file", "why": "", "record_ids": [str(item.pk)], "clause": ""},
    ])
    assert latest_check(event)["needs"][0]["records"] == []


def test_a_reply_never_threads_onto_a_colleagues_unfiled_email(project, user, colleague):
    ProjectMembership.objects.create(project=project, user=colleague, role="member")
    mine = MailboxConnection.objects.create(project=project, user=user, address="ruby@buildco.example", connected_at=timezone.now())
    theirs = MailboxConnection.objects.create(project=project, user=colleague, address="noor@buildco.example", connected_at=timezone.now())
    original, _ = receive_email(mine, b"From: Layla <l@engineer.example>\nSubject: IPC 7\nMessage-ID: <ipc7@x>\n\nDeductions.")
    reply, _ = receive_email(theirs, b"From: noor@buildco.example\nSubject: RE: IPC 7\nMessage-ID: <r1@x>\nIn-Reply-To: <ipc7@x>\n\nNotes attached.")
    assert reply.responds_to is None
    # Once Ruby shares it by filing, a later reply can thread onto it.
    services.file_item(user, original, [services.create_event(user, project, title="IPC 7")])
    later, _ = receive_email(theirs, b"From: noor@buildco.example\nSubject: RE: IPC 7\nMessage-ID: <r2@x>\nIn-Reply-To: <ipc7@x>\n\nMore.")
    assert later.responds_to == original
