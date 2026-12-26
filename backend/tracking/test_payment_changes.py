"""Anything recorded on a payment can be corrected, and what depends on it follows."""
from datetime import date

import pytest

from audit.models import AuditLog
from conftest import api_client
from projects.models import ProjectMembership
from tracking import payments
from tracking.models import ContractDate, Payment


@pytest.fixture
def october(project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    ContractDate.objects.create(project=project, rule="ipc", state="period", period_days=28, counted_from="statement_received", confirmed_by=user)
    payment = Payment.objects.create(project=project, month=date(2026, 10, 1))
    payments.record_statement(user, payment, date(2026, 11, 14), "4850000")
    return payment


def act(user, payment, action, body=None):
    response = api_client(user).post(f"/api/projects/{payment.project_id}/payments/{payment.pk}/{action}/", body or {}, format="json")
    payment.refresh_from_db()
    return response


def test_the_statement_can_be_corrected_and_its_dates_follow(october, user):
    data = act(user, october, "statement-change", {"amount": "4900000", "sent_on": "2026-11-13", "received_on": "2026-11-16"}).json()
    assert data["asked"] == 4900000 and data["due"]["ipc"] == "2026-12-14"
    assert act(user, october, "statement-change", {"amount": "1", "sent_on": "2026-11-13", "received_on": "2026-11-01"}).status_code == 400


def test_an_ipc_on_the_wrong_month_can_be_taken_off(october, user):
    payments.record_ipc(user, october, date(2026, 12, 10), "3920000", [{"kind": "refused", "amount": "930000"}])
    data = act(user, october, "ipc-remove").json()
    assert data["stage"] == "waiting_ipc" and data["certified"] is None and data["refused"] == 0
    assert not october.milestones.filter(kind="certified", undone_at__isnull=True).exists()


def test_an_ipc_stays_while_money_was_paid_against_it(october, user):
    payments.record_ipc(user, october, date(2026, 12, 10), "3920000")
    payments.record_receipt(user, october, date(2026, 12, 20), "100")
    assert act(user, october, "ipc-remove").status_code == 400


def test_correcting_money_received_reopens_a_payment_that_isnt_paid(october, user):
    payments.record_ipc(user, october, date(2026, 12, 10), "3920000")
    receipt = payments.record_receipt(user, october, date(2026, 12, 20), "3920000")
    payments.close(user, october)
    url = f"/api/projects/{october.project_id}/payments/{october.pk}/receipts/{receipt.pk}/"
    assert api_client(user).patch(url, {"received_on": "2026-12-21", "amount": "392000"}, format="json").status_code == 204
    october.refresh_from_db()
    assert october.closed_on is None and payments.received(october) == 392000
    assert api_client(user).delete(url).status_code == 204
    assert payments.received(october) == 0


def test_a_payment_closed_too_soon_can_be_reopened(october, user):
    payments.record_ipc(user, october, date(2026, 12, 10), "100")
    payments.record_receipt(user, october, date(2026, 12, 20), "100")
    payments.close(user, october)
    assert act(user, october, "reopen").json()["closed_on"] is None
    assert AuditLog.objects.filter(action="payment.reopened").exists()


def test_another_project_cannot_touch_a_receipt(october, user, other_project):
    receipt = payments.record_receipt(user, october, date(2026, 12, 20), "100")
    url = f"/api/projects/{other_project.pk}/payments/{october.pk}/receipts/{receipt.pk}/"
    assert api_client(other_project.owner).delete(url).status_code == 404
