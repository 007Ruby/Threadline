"""Payments: made each month, moved on by records, deductions apart from refused work, and late payments."""
from datetime import date
from decimal import Decimal

import pytest
from django.utils import timezone

from conftest import api_client
from projects.models import MailboxConnection, ProjectMembership
from records.intake import receive_email
from records.models import AISuggestion
from tracking import payments
from tracking.checks import run_checks
from tracking.models import ContractDate, Payment


@pytest.fixture
def setup(project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    for rule, days, start in (("monthly_statement", 7, "month_end"), ("ipc", 28, "statement_sent"), ("payment", 56, "ipc_received")):
        ContractDate.objects.create(project=project, rule=rule, state="period", period_days=days, counted_from=start, confirmed_by=user)
    return project


def url(project, suffix=""):
    return f"/api/projects/{project.pk}/payments/{suffix}"


def test_novembers_payment_appears_before_any_email(setup, user, monkeypatch):
    monkeypatch.setattr(timezone, "localdate", lambda: date(2026, 12, 3))
    data = api_client(user).get(url(setup)).json()
    assert [row["month_label"] for row in data["payments"]] == ["December 2026", "November 2026"]
    november = data["payments"][1]
    assert november["status"] == "Statement due" and november["due"]["statement"] == "2026-12-07"


def test_no_confirmed_statement_date_makes_no_payment(project, user):
    assert payments.ensure_months(project, date(2026, 12, 3)) == []


def test_the_statement_email_moves_it_without_duplicating(setup, user, monkeypatch):
    monkeypatch.setattr(timezone, "localdate", lambda: date(2026, 12, 3))
    run_checks(setup)
    box = MailboxConnection.objects.create(project=setup, user=user, address="ruby@gulf.test", connected_at=timezone.now())
    item, _ = receive_email(box, b"From: Ruby <ruby@gulf.test>\nTo: o@engineer.example\nSubject: Interim Payment Application 11 - November statement\nMessage-ID: <st@x>\nDate: Wed, 2 Dec 2026 08:00:00 +0400\n\nAttached.")
    run_checks(setup)
    card = AISuggestion.objects.get(type="statement_sent")
    assert card.payment.month == date(2026, 11, 1)
    api_client(user).post(f"/api/projects/{setup.pk}/suggestions/{card.pk}/accept/", {"form": {"on": "2026-12-02", "amount": None}}, format="json")
    assert Payment.objects.filter(project=setup).count() == 2
    november = Payment.objects.get(month=date(2026, 11, 1))
    assert payments.stage(november) == "waiting_ipc"
    payments.record_statement(user, november, date(2026, 12, 4))  # A second statement email adds nothing.
    assert november.sent_records.count() == 1


def test_retention_is_not_refused_work(setup, user):
    payment = Payment.objects.create(project=setup, month=date(2026, 11, 1))
    payments.record_statement(user, payment, date(2026, 12, 2), "1000000")
    client = api_client(user)
    data = client.post(url(setup, f"{payment.pk}/ipc/"), {"certified_on": "2026-12-20", "certified_amount": "800000", "lines": [
        {"kind": "retention", "amount": "50000"}, {"kind": "refused", "amount": "150000"}]}, format="json").json()
    assert data["refused"] == 150000 and [d["label"] for d in data["deductions"]] == ["Retention"]
    assert data["no_tax_invoice"] is True and data["status"] == "Certified, no tax invoice"
    line = data["refused_lines"][0]["id"]
    data = client.post(url(setup, f"{payment.pk}/refused/"), {"line_id": line, "decision": "event"}, format="json").json()
    assert data["refused"] == 0 and data["event_id"]


def test_a_late_payment_suggests_a_follow_up(setup, user, monkeypatch):
    payment = Payment.objects.create(project=setup, month=date(2026, 9, 1))
    payments.record_statement(user, payment, date(2026, 10, 2))
    payments.record_ipc(user, payment, date(2026, 10, 20), "500000")
    payments.record_invoice(user, payment, date(2026, 10, 21))
    payments.record_receipt(user, payment, date(2026, 12, 1), "200000")
    monkeypatch.setattr(timezone, "localdate", lambda: date(2026, 12, 20))
    assert payments.status(payment) == "Overdue" and payments.overdue_amount(payment) == Decimal("300000.00")
    run_checks(setup)
    assert not AISuggestion.objects.filter(payment=payment).exists()  # What's next says it's late; no card repeats it.
    assert not AISuggestion.objects.filter(type__icontains="suspen").exists()


def test_it_closes_only_when_the_certified_amount_is_in(setup, user):
    payment = Payment.objects.create(project=setup, month=date(2026, 9, 1))
    payments.record_ipc(user, payment, date(2026, 10, 20), "500000")
    payments.record_receipt(user, payment, date(2026, 12, 1), "200000")
    client = api_client(user)
    assert client.post(url(setup, f"{payment.pk}/close/")).status_code == 400  # Part paid stays open.
    payments.record_receipt(user, payment, date(2026, 12, 10), "300000")
    assert client.post(url(setup, f"{payment.pk}/close/")).json()["status"] == "Paid"


def test_deductions_come_from_the_fixed_list(setup, user):
    payment = Payment.objects.create(project=setup, month=date(2026, 9, 1))
    response = api_client(user).post(url(setup, f"{payment.pk}/ipc/"), {"certified_on": "2026-10-20", "certified_amount": "1", "lines": [{"kind": "penalty", "amount": "5"}]}, format="json")
    assert response.status_code == 400


def test_months_appear_when_the_contract_gives_no_deadline(project, user):
    ContractDate.objects.create(project=project, rule="monthly_statement", state="no_fixed_period", confirmed_by=user)
    assert [str(p.month) for p in payments.ensure_months(project, date(2026, 12, 3))] == ["2026-11-01", "2026-12-01"]
    assert [str(p.month) for p in payments.ensure_months(project, date(2027, 1, 3))] == ["2027-01-01"]


def test_months_follow_the_first_one_added_by_hand(project):
    Payment.objects.create(project=project, month=date(2026, 11, 1))
    assert [str(p.month) for p in payments.ensure_months(project, date(2026, 12, 3))] == ["2026-12-01"]


def test_a_statement_with_no_deadline_is_ready_after_the_month_and_never_late(project, user, monkeypatch):
    from tracking import whats_next

    december = Payment.objects.create(project=project, month=date(2026, 12, 1))
    monkeypatch.setattr(timezone, "localdate", lambda *args: date(2026, 12, 20))
    [step] = whats_next.for_payment(december, user)["items"]
    assert step["waiting"] and "can go once the month ends on 31 December" in step["text"]
    monkeypatch.setattr(timezone, "localdate", lambda *args: date(2027, 3, 1))
    [step] = whats_next.for_payment(december, user)["items"]
    assert not step["waiting"] and step["due_date"] is None and payments.status(december) == "Statement not sent"
