"""Payment emails are suggested for their payment, not for an event."""
from datetime import date
from types import SimpleNamespace

import pytest
from django.utils import timezone

from projects.models import MailboxConnection, ProjectMembership
from records.intake import receive_email
from records.models import AISuggestion
from records.triage import INSTRUCTIONS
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


def test_an_ipc_email_is_suggested_for_its_payment_without_the_ai(october, user, mailbox):
    payments.record_statement(user, october, date(2026, 11, 14))
    item = email(mailbox, "Interim Payment Certificate No. 7")
    suggestion = AISuggestion.objects.get(item=item, status="pending")
    assert suggestion.type == "existing_event" and suggestion.event == october.file


def test_an_email_about_a_certified_ipc_joins_that_payment(october, user, mailbox):
    """"IPC 7 deductions" belongs with IPC 7, not with the next payment waiting for a certificate."""
    payments.record_statement(user, october, date(2026, 11, 14))
    certificate = email(mailbox, "Interim Payment Certificate No. 7 (IPC 7)")
    payments.record_ipc(user, october, date(2026, 12, 10), "3920000", item=certificate)
    later = Payment.objects.create(project=october.project, month=date(2026, 11, 1))
    payments.record_statement(user, later, date(2026, 12, 7))
    assert payments.matching(email(mailbox, "IPC 7 deductions", key="b"))[0] == october


def test_a_method_statement_is_not_a_payment_statement(october, mailbox):
    item = email(mailbox, "Method statement for piling", sender="Ruby <ruby@gulf.test>", to="l@engineer.example", day="14 Nov 2026")
    assert payments.matching(item) is None


def test_the_ai_is_told_payments_are_not_events():
    assert "Payments\nare never events." in INSTRUCTIONS


def test_minutes_that_only_mention_an_ipc_are_not_a_certificate():
    from tracking.payments import _step

    assert _step(SimpleNamespace(title="Minutes of Progress Meeting No. 18", references=["IPC 7", "EI-044"]), "received") is None
    assert _step(SimpleNamespace(title="Interim Payment Certificate No. 7", references=[]), "received") == "ipc"


def test_an_ipc_goes_to_the_month_with_its_number_not_just_the_earliest(october, user, mailbox):
    """IPC 8 is November's, even while October is still waiting for IPC 7."""
    payments.record_statement(user, october, date(2026, 11, 14))
    october.sent_records.update(title="Interim Statement No. 7")
    november = Payment.objects.create(project=october.project, month=date(2026, 11, 1))
    payments.record_statement(user, november, date(2026, 12, 7))
    november.sent_records.update(title="Interim Statement No. 8")
    item = email(mailbox, "Interim Payment Certificate No. 8")
    assert payments.matching(item) == (november, "ipc")
    assert payments.why_matched(november, item, "ipc") == "Its subject says No. 8, the same as the statement for November."
    assert payments.matching(email(mailbox, "Interim Payment Certificate No. 9", key="b")) is None  # Neither month's.


def test_without_a_number_it_says_why_that_month(october, user, mailbox):
    payments.record_statement(user, october, date(2026, 11, 14))
    item = email(mailbox, "Interim Payment Certificate")
    assert payments.matching(item) == (october, "ipc")
    assert payments.why_matched(october, item, "ipc") == "October is the earliest payment still waiting for its IPC."
    assert payments.number(october) is None


def test_money_paid_against_an_ipc_is_not_the_ipc():
    from tracking.payments import _step

    for title in ("Remittance advice — IPC 5", "Payment advice: Interim Payment Certificate No. 5"):
        assert _step(SimpleNamespace(title=title), "received") == "receipt"
