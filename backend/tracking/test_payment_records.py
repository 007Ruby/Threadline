"""A payment keeps its own emails and trail, and never shows up as an event."""
from datetime import date

import pytest
from django.utils import timezone

from conftest import api_client
from projects.models import MailboxConnection, ProjectMembership
from records import services
from records.intake import receive_email
from records.models import Event, Item
from tracking import payments
from tracking.models import Payment


@pytest.fixture
def october(project, user, colleague):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    ProjectMembership.objects.create(project=project, user=colleague, role="member")
    return Payment.objects.create(project=project, month=date(2026, 10, 1))


@pytest.fixture
def mailbox(project, user):
    return MailboxConnection.objects.create(project=project, user=user, address="ruby@gulf.test", connected_at=timezone.now())


def email(mailbox, subject, sender="Layla <l@engineer.example>", to="ruby@gulf.test", day="10 Dec 2026", key="a"):
    raw = f"From: {sender}\nTo: {to}\nSubject: {subject}\nMessage-ID: <{key}@x>\nDate: {day} 08:00:00 +0400\n\nPlease see attached."
    return receive_email(mailbox, raw.encode())[0]


def url(payment, suffix=""):
    return f"/api/projects/{payment.project_id}/{suffix}"


def test_every_payment_has_a_file_that_is_not_an_event(october, user):
    assert october.file.is_payment and not Event.objects.exists()
    assert api_client(user).get(url(october, "events/")).json() == []


def test_an_email_filed_under_a_payment_is_on_its_trail(october, user, colleague):
    item = services.create_manual_item(user, october.project, "Call about IPC 7", "They will pay in January.", date(2026, 12, 12))
    client = api_client(user)
    filed = client.post(url(october, f"items/{item.pk}/link/"), {"event_ids": [str(october.file_id)]}, format="json").json()
    assert filed["tab"] == "filed" and filed["events"] == [{"id": str(october.file_id), "title": "October 2026 payment"}]
    seen = api_client(colleague).get(url(october, f"payments/{october.pk}/")).json()
    assert [row["title"] for row in seen["timeline"]] == ["Call about IPC 7"]


def test_a_private_email_on_a_payment_shows_only_to_its_owner(october, user, colleague):
    item = services.create_manual_item(user, october.project, "Our cash position", "", date(2026, 12, 12))
    services.file_item(user, item, [october.file], private=True)
    path = url(october, f"payments/{october.pk}/")
    assert len(api_client(user).get(path).json()["timeline"]) == 1 and api_client(colleague).get(path).json()["timeline"] == []


def test_accepting_the_statement_files_its_email_under_the_payment(october, user, mailbox):
    item = email(mailbox, "Interim Statement No. 7", sender="Ruby <ruby@gulf.test>", to="l@engineer.example", day="14 Nov 2026")
    payments.record_statement(user, october, date(2026, 11, 14), item=item)
    row = payments.timeline(october, user)[0]
    assert row["title"] == "Interim Statement No. 7" and row["sent_as"]["document_kind"] == "statement"


def test_money_received_is_on_the_trail(october, user):
    payments.record_receipt(user, october, date(2026, 12, 14), "1000000")
    assert payments.timeline(october, user)[0]["title"] == "AED 1,000,000.00 received"


def test_opening_the_file_as_an_event_points_to_the_payment(october, user):
    assert api_client(user).get(url(october, f"events/{october.file_id}/")).json()["payment_id"] == str(october.pk)


def test_disputing_refused_work_opens_an_event_with_the_shared_records(october, user):
    shared = services.create_manual_item(user, october.project, "IPC 7", "", date(2026, 12, 10))
    hidden = services.create_manual_item(user, october.project, "Private note", "", date(2026, 12, 11))
    services.file_item(user, shared, [october.file])
    services.file_item(user, hidden, [october.file], private=True)
    event = payments.open_event(user, october, "Refused work: October 2026 payment")
    assert [link.item.title for link in event.item_links.all()] == ["IPC 7"]


def test_deleting_a_payment_removes_its_file(october):
    file = october.file_id
    october.delete()
    assert not Event.files.filter(pk=file).exists() and Item.objects.count() == 0
