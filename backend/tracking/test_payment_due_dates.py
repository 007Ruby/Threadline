"""Payment due dates count from whatever the contract says, never from the IPC by habit."""
from datetime import date

import pytest

from conftest import api_client
from projects.models import ProjectMembership
from tracking import payments
from tracking.models import ContractDate, Payment


def rule(project, user, name, days, start):
    ContractDate.objects.create(project=project, rule=name, state="period", period_days=days, counted_from=start, confirmed_by=user,
                                source_label="Part I, 14.7", source_quote="within 56 (fifty-six) days")


@pytest.fixture
def october(project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    payment = Payment.objects.create(project=project, month=date(2026, 10, 1))
    payments.record_statement(user, payment, date(2026, 11, 14))
    payments.record_ipc(user, payment, date(2026, 12, 10), "3920000")
    return payment


def test_payment_counts_from_the_engineer_receiving_the_statement(project, user, october):
    rule(project, user, "payment", 56, "statement_received")
    assert payments.due_dates(october)["payment"] == date(2027, 1, 9)  # Not 4 February, 56 days from the IPC.


def test_recording_when_it_was_received_moves_the_due_date(project, user, october):
    rule(project, user, "payment", 56, "statement_received")
    url = f"/api/projects/{project.pk}/payments/{october.pk}/statement-received/"
    data = api_client(user).post(url, {"received_on": "2026-11-16"}, format="json").json()
    assert data["due"]["payment"] == "2027-01-11"


@pytest.mark.parametrize(("start", "due"), [("ipc_received", date(2027, 2, 4)), ("statement_sent", date(2027, 1, 9))])
def test_another_starting_point_is_followed_too(project, user, october, start, due):
    rule(project, user, "payment", 56, start)
    assert payments.due_dates(october)["payment"] == due


def test_no_date_until_the_clock_starts(project, user, october):
    rule(project, user, "payment", 30, "invoice_sent")
    assert payments.due_dates(october)["payment"] is None
    payments.record_invoice(user, october, date(2026, 12, 11))
    assert payments.due_dates(october)["payment"] == date(2027, 1, 10)


def test_the_payment_explains_its_due_date(project, user, october):
    rule(project, user, "payment", 56, "statement_received")
    why = payments.data(october, full=True)["why"]
    assert (why["start"], why["days"], why["due"]) == (date(2026, 11, 14), 56, date(2027, 1, 9))
    assert why["counted_from_label"] == "the Engineer receiving the statement" and why["clause"]["quote"] == "within 56 (fifty-six) days"


def test_received_before_it_was_sent_is_refused(project, user, october):
    url = f"/api/projects/{project.pk}/payments/{october.pk}/statement-received/"
    assert api_client(user).post(url, {"received_on": "2026-11-01"}, format="json").status_code == 400


def test_why_says_who_typed_a_period(project, user, october):
    ContractDate.objects.create(project=project, rule="payment", state="period", period_days=30, counted_from="ipc_received", confirmed_by=user, entered_by_hand=True)
    from tracking.whats_next import _why_payment

    why = _why_payment(october, "payment")
    assert why["entered_by"] == (user.display_name or user.username) and why["clause"] is None
