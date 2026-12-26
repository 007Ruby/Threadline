"""An event that is really a payment moves into Payments, when a manager says so."""
from datetime import date

import pytest

from conftest import api_client
from projects.models import MailboxConnection, ProjectMembership
from records import services
from records.models import AISuggestion, Deadline, ItemEventLink
from tracking import issues, payments, whats_next
from tracking.models import Issue, Payment


@pytest.fixture
def october(project, user, colleague):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    ProjectMembership.objects.create(project=project, user=colleague, role="member")
    payment = Payment.objects.create(project=project, month=date(2026, 10, 1))
    payments.record_statement(user, payment, date(2026, 11, 14))
    payment.sent_records.update(title="Interim Statement No. 7")
    return payment


@pytest.fixture
def event(project, user, october):
    event = services.create_event(user, project, title="IPC 7 certified short")
    shared, private = (services.create_manual_item(user, project, title, "", date(2026, 12, 10)) for title in ("IPC 7", "What we'd settle for"))
    services.file_item(user, shared, [event])
    services.file_item(user, private, [event], private=True)
    services.add_deadline(user, event, action="Payment of IPC 7 due", start_date=date(2026, 11, 14), period_days=56)
    return event


def question(event, user):
    return next((s for s in whats_next.for_event(event, user)["items"] if s["kind"] == "is_payment"), None)


def move(user, event, **body):
    return api_client(user).post(f"/api/projects/{event.project_id}/events/{event.pk}/move-to-payment/", body, format="json")


def test_it_is_asked_with_the_right_month_ready(event, user, october):
    step = question(event, user)
    assert step["payment_id"] == str(october.pk) and step["choices"] == [{"id": str(october.pk), "month": "October 2026"}]


def test_moving_takes_its_records_and_leaves_no_event(event, user, colleague, october):
    assert move(user, event, payment_id=str(october.pk)).json() == {"payment_id": str(october.pk)}
    filed = ItemEventLink.objects.filter(event=october.file, unlinked_at__isnull=True)
    assert set(filed.values_list("item__title", flat=True)) == {"IPC 7", "What we'd settle for"}
    assert "What we'd settle for" not in str(payments.timeline(october, colleague))  # Still private.
    event.refresh_from_db()
    assert event.binned_at and event.deadlines.get().status == Deadline.Status.NOT_APPLICABLE


def test_no_is_remembered(event, user):
    move(user, event, stays_event=True)
    event.refresh_from_db()
    assert question(event, user) is None


def test_a_dispute_or_an_event_with_a_notice_stays_an_event(event, user, project, october):
    dispute = payments.open_event(user, october, "Refused work: October 2026 payment")
    assert question(dispute, user) is None
    assert question(services.create_event(user, project, title="Tower crane breakdown"), user) is None
    issues.start(user, event, Issue.Kind.NOTICE)
    assert question(event, user) is None and move(user, event, payment_id=str(october.pk)).status_code == 400


def test_only_a_manager_is_asked_or_may_move_it(event, colleague, october):
    assert question(event, colleague) is None
    assert move(colleague, event, payment_id=str(october.pk)).status_code == 403


def test_a_payment_in_another_project_is_not_a_choice(event, user, other_project):
    theirs = Payment.objects.create(project=other_project, month=date(2026, 10, 1))
    assert move(user, event, payment_id=str(theirs.pk)).status_code == 404


def test_a_payment_email_with_no_certain_month_is_never_a_new_event(project, user, october):
    """IPC 9 matches no month here, and with no AI it used to be offered as an event of its own."""
    from django.utils import timezone

    from records.intake import receive_email

    box = MailboxConnection.objects.create(project=project, user=user, address="ruby@gulf.test", connected_at=timezone.now())
    item, _ = receive_email(box, b"From: Layla <l@engineer.example>\nTo: ruby@gulf.test\nSubject: Interim Payment Certificate No. 9\nMessage-ID: <n@x>\n"
                                 b"Date: Thu, 10 Dec 2026 08:00:00 +0400\n\nAttached.")
    suggestion = AISuggestion.objects.get(item=item, status="pending")
    assert suggestion.type == "existing_event" and suggestion.event == october.file and "please check it" in suggestion.reason
