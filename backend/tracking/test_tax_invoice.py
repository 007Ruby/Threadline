"""The tax invoice adds VAT, so what the Employer owes is its total, not the certified amount."""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from conftest import api_client
from projects.models import ProjectMembership
from tracking import payments, sending
from tracking.models import ContractDate, Payment


@pytest.fixture
def certified(project, user):
    """Certified at AED 1,000,000, with payment already late."""
    today = timezone.localdate()
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    ContractDate.objects.create(project=project, rule="payment", state="period", period_days=56, counted_from="statement_received", confirmed_by=user)
    payment = Payment.objects.create(project=project, month=date(2026, 6, 1))
    payments.record_statement(user, payment, today - timedelta(days=60), "1000000")
    payments.record_ipc(user, payment, today - timedelta(days=30), "1000000")
    return payment


def send(user, payment, **body):
    url = f"/api/projects/{payment.project_id}/payments/{payment.pk}/invoice/"
    data = api_client(user).post(url, {"sent_on": "2026-12-01", **body}, format="json").json()
    payment.refresh_from_db()
    return data


def test_the_form_starts_with_vat_added_in_the_uae_only(certified):
    assert payments.data(certified, full=True)["invoice"] == {"number": "", "amount": None, "suggested": Decimal("1050000.00")}
    certified.project.currency = "GBP"
    assert payments.with_vat(certified) == Decimal("1000000.00")


def test_what_is_owed_and_late_includes_the_vat(certified, user):
    assert payments.overdue_amount(certified) == Decimal("1000000")  # Until there's an invoice.
    data = send(user, certified, number="TI-007", amount="1050000")
    assert data["invoice"]["number"] == "TI-007" and data["owed"] == 1050000 and data["overdue"] == 1050000


def test_the_certified_amount_alone_does_not_close_it(certified, user):
    send(user, certified, amount="1050000")
    payments.record_receipt(user, certified, date(2026, 12, 20), "1000000")
    assert payments.status(certified) == "Overdue" and payments.overdue_amount(certified) == Decimal("50000")
    payments.record_receipt(user, certified, date(2026, 12, 22), "50000")
    payments.close(user, certified)
    assert certified.closed_on


def test_sending_it_again_corrects_it(certified, user):
    send(user, certified, number="TI-007", amount="1050000")
    send(user, certified, amount="1000000", sent_on="2026-12-03")
    assert certified.sent_records.filter(kind="invoice").count() == 1
    assert certified.invoice_number == "TI-007" and certified.invoice_amount == Decimal("1000000")
    assert payments.invoice(certified).sent_on == date(2026, 12, 3)


def test_undoing_the_invoice_takes_its_vat_away(certified, user):
    send(user, certified, amount="1050000")
    sending.unmark(user, payments.invoice(certified))
    certified.refresh_from_db()
    assert payments.owed(certified) == Decimal("1000000") and payments.stage(certified) == "tax_invoice"


def test_the_chatbot_and_drafts_know_the_invoice(certified, user):
    assert payments.invoice_words(certified) == "no tax invoice sent"
    send(user, certified, number="TI-007", amount="1050000")
    assert payments.invoice_words(certified) == "tax invoice TI-007 for 1050000.00 including VAT"
