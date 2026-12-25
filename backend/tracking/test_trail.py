"""Marking as sent, milestones and the trail."""
from datetime import date

import pytest
from django.utils import timezone

from audit.models import AuditLog
from conftest import api_client
from projects.models import MailboxConnection, ProjectMembership
from records import services
from records.intake import receive_email
from records.models import Deadline
from tracking.models import Milestone, SentRecord


@pytest.fixture
def site(project, user, colleague):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    ProjectMembership.objects.create(project=project, user=colleague, role="member")
    event = services.create_event(user, project, title="Crane breakdown")
    box = MailboxConnection.objects.create(project=project, user=user, address="ruby@gulf.test", connected_at=timezone.now())
    sent, _ = receive_email(box, b"From: Ruby <ruby@gulf.test>\nTo: Omar <o@engineer.example>\nSubject: Notice of claim TC-1\nMessage-ID: <s1@x>\nDate: Tue, 15 Dec 2026 08:00:00 +0400\n\nNotice under 20.1.")
    services.file_item(user, sent, [event])
    return event, sent


def url(project, suffix):
    return f"/api/projects/{project.pk}/{suffix}"


def notice_due(event, user, **fields):
    return Deadline.objects.create(event=event, action="Give notice", start_date=date(2026, 12, 9), period_days=28,
                                   confirmed_by=user, contract_rule="notice", starts_from="aware", **fields)


def timeline(client, project, event):
    return client.get(url(project, f"events/{event.pk}/")).json()["timeline"]


def test_marking_by_hand_adds_one_row_and_completes_the_due_date(site, project, user):
    event, _ = site
    due = notice_due(event, user)
    client = api_client(user)
    response = client.post(url(project, f"events/{event.pk}/sent/"), {
        "kind": "notice", "title": "Notice of claim: TC-1", "sent_on": "2026-12-16", "recipient": "Omar Haddad", "method": "letter",
    }, format="json")
    assert response.status_code == 201
    due.refresh_from_db()
    assert due.status == "done"
    rows = [row for row in timeline(client, project, event) if row["kind"] == "sent"]
    assert len(rows) == 1 and rows[0]["party"] == "Omar Haddad" and rows[0]["sent_as"]["document_label"] == "Notice"
    assert AuditLog.objects.filter(action="document.marked_sent").exists()


def test_a_sent_email_is_labelled_not_repeated(site, project, user):
    event, email = site
    client = api_client(user)
    client.post(url(project, f"events/{event.pk}/sent/"), {"kind": "notice", "item_id": str(email.pk), "sent_on": "2026-12-15"}, format="json")
    rows = timeline(client, project, event)
    assert [row["kind"] for row in rows] == ["email"]
    assert rows[0]["sent_as"]["document_kind"] == "notice" and rows[0]["party"] == "Omar <o@engineer.example>"


def test_undo_reopens_the_due_date(site, project, user):
    event, _ = site
    due = notice_due(event, user)
    client = api_client(user)
    sent = client.post(url(project, f"events/{event.pk}/sent/"), {"kind": "notice", "title": "Notice", "sent_on": "2026-12-16"}, format="json").json()
    client.delete(url(project, f"sent/{sent['id']}/"))
    due.refresh_from_db()
    assert due.status == "open" and not SentRecord.objects.exists()


def test_received_by_them_cannot_come_first(site, project, user):
    event, _ = site
    response = api_client(user).post(url(project, f"events/{event.pk}/sent/"), {
        "kind": "notice", "title": "Notice", "sent_on": "2026-12-16", "received_on": "2026-12-10"}, format="json")
    assert response.status_code == 400


def test_a_milestone_moves_due_dates_counted_from_it(site, project, user):
    event, _ = site
    due = notice_due(event, user)
    done = notice_due(event, user, status=Deadline.Status.DONE)
    client = api_client(user)
    made = client.post(url(project, f"events/{event.pk}/milestones/"), {"kind": "became_aware", "on_date": "2026-12-11"}, format="json").json()
    due.refresh_from_db()
    done.refresh_from_db()
    assert due.due_date == date(2027, 1, 8) and done.start_date == date(2026, 12, 9)
    client.patch(url(project, f"milestones/{made['id']}/"), {"on_date": "2026-12-10"}, format="json")
    due.refresh_from_db()
    assert due.due_date == date(2027, 1, 7)
    assert AuditLog.objects.filter(action="deadline.moved_by_milestone").count() == 2


def test_milestones_show_on_the_trail_and_can_be_undone(site, project, user, colleague):
    event, _ = site
    client = api_client(colleague)  # Anyone on the project.
    made = client.post(url(project, f"events/{event.pk}/milestones/"), {"kind": "effects_ended", "on_date": "2026-12-20"}, format="json").json()
    rows = [row for row in timeline(client, project, event) if row["kind"] == "milestone"]
    assert rows[0]["title"] == "Effects ended"
    client.delete(url(project, f"milestones/{made['id']}/"))
    assert not [row for row in timeline(client, project, event) if row["kind"] == "milestone"]
    assert Milestone.objects.get().undone_at is not None  # Kept for the history.


def test_payment_milestones_are_not_offered_on_events(site, project, user):
    event, _ = site
    response = api_client(user).post(url(project, f"events/{event.pk}/milestones/"), {"kind": "paid", "on_date": "2026-12-20"}, format="json")
    assert response.status_code == 400


def test_colleagues_do_not_see_private_emails_or_their_labels(site, project, user, colleague):
    event, email = site
    email.private = True
    email.save()
    api_client(user).post(url(project, f"events/{event.pk}/sent/"), {"kind": "notice", "item_id": str(email.pk), "sent_on": "2026-12-15"}, format="json")
    assert timeline(api_client(colleague), project, event) == []
