"""What's next on a payment, and across all of them."""
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from conftest import api_client
from projects.models import ProjectMembership
from tracking import payments, whats_next
from tracking.models import ContractDate, Payment, PaymentLine


@pytest.fixture
def today():
    return timezone.localdate()


@pytest.fixture
def payment(project, user, today):
    """Last month's payment, on a contract that counts everything from the Engineer receiving the IPA."""
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    for rule, days, start in (("monthly_statement", 7, "month_end"), ("ipc", 28, "statement_received"), ("payment", 56, "statement_received")):
        ContractDate.objects.create(project=project, rule=rule, state="period", period_days=days, counted_from=start, confirmed_by=user,
                                    source_label="Sub-Clause 14.7", source_quote="within 56 days")
    return Payment.objects.create(project=project, month=payments.month_start(payments.month_start(today) - timedelta(days=1)))


def items(payment, user):
    payment.refresh_from_db()
    return whats_next.for_payment(payment, user)["items"]


def post(user, payment, action, body):
    return api_client(user).post(f"/api/projects/{payment.project_id}/payments/{payment.pk}/{action}/", body, format="json")


def test_each_step_follows_what_was_recorded(payment, user, today):
    [step] = items(payment, user)
    assert step["kind"] == "statement" and step["subject"] == "IPA" and step["due_date"] is not None
    payments.record_statement(user, payment, today - timedelta(days=10), "500000")
    [step] = items(payment, user)
    assert step["kind"] == "ipc" and step["waiting"] and "You asked for AED 500,000." in step["text"]
    payments.record_ipc(user, payment, today, "400000", [{"kind": "retention", "amount": "100000"}])
    [step] = items(payment, user)
    assert step["kind"] == "invoice" and "could hold up payment" in step["text"]
    payments.record_invoice(user, payment, today)
    [step] = items(payment, user)
    assert step["kind"] == "money" and step["subject"] == "AED 400,000" and step["due_date"] == today + timedelta(days=46)
    assert step["why"]["clause"]["label"] == "Sub-Clause 14.7" and step["why"]["days"] == 56
    payments.record_receipt(user, payment, today, "400000")
    [step] = items(payment, user)
    assert step["kind"] == "paid"
    payments.close(user, payment)
    assert items(payment, user) == []


def test_late_money_says_what_is_still_to_come(payment, user, today):
    payments.record_statement(user, payment, today - timedelta(days=60))
    payments.record_ipc(user, payment, today - timedelta(days=30), "400000")
    payments.record_invoice(user, payment, today - timedelta(days=30))
    payments.record_receipt(user, payment, today - timedelta(days=2), "100000")
    [step] = items(payment, user)
    assert not step["waiting"] and step["due_date"] == today - timedelta(days=4)
    assert step["text"] == "AED 100,000 has arrived. AED 300,000 is still to come."
    assert "Don't add it to another IPA" in step["why"]["note"]


def test_the_vat_is_explained_when_the_invoice_is_more_than_was_certified(payment, user, today):
    payments.record_statement(user, payment, today - timedelta(days=60))
    payments.record_ipc(user, payment, today - timedelta(days=30), "800000")
    payments.record_invoice(user, payment, today - timedelta(days=30), amount="840000")
    text = lambda: items(payment, user)[0]["text"]  # noqa: E731
    assert text().startswith("AED 800,000 certified, plus 5% VAT. The Employer had until ")
    payment.invoice_amount = 820000  # Not the usual rate, so no rate is claimed.
    payment.save()
    assert text().startswith("AED 800,000 certified, and the tax invoice says AED 820,000.")


def test_no_tax_invoice_needed_moves_it_on_and_can_be_undone(payment, user, today):
    payments.record_statement(user, payment, today)
    payments.record_ipc(user, payment, today, "400000")
    assert post(user, payment, "invoice-needed", {"needed": False}).status_code == 200
    assert [i["kind"] for i in items(payment, user)] == ["money"]
    post(user, payment, "invoice-needed", {"needed": True})
    assert items(payment, user)[0]["kind"] == "invoice"


def test_refused_work_is_asked_about_then_goes_in_the_next_statement(payment, user, today):
    payments.record_statement(user, payment, today)
    payments.record_ipc(user, payment, today, "400000", [{"kind": "refused", "amount": "90000"}])
    line = PaymentLine.objects.get(payment=payment)
    assert "What do you want to do about the AED 90,000 refused?" in [i["title"] for i in items(payment, user)]
    post(user, payment, "refused", {"line_id": str(line.pk), "decision": "ask_later"})
    assert "refused" not in [i["kind"] for i in items(payment, user)]
    this_month = payments.start_month(user, payment.project, today)
    assert [r["text"] for r in items(this_month, user)[0]["remember"]] == [f"Include the AED 90,000 left out of {payment.month:%B}'s IPC, which you chose to ask for again."]
    post(user, payment, "refused", {"line_id": str(line.pk), "decision": "open"})  # Undo.
    line.refresh_from_db()
    assert line.decision == "open" and line.amount == Decimal("90000")


def test_suspension_and_termination_are_never_suggested(payment, user, today):
    payments.record_statement(user, payment, today - timedelta(days=200))
    payments.record_ipc(user, payment, today - timedelta(days=170), "400000")
    payments.record_invoice(user, payment, today - timedelta(days=170))
    said = " ".join(f"{i['title']} {i['text']}" for i in items(payment, user)).lower()
    assert "suspen" not in said and "terminat" not in said


def test_the_payments_page_lists_only_what_needs_someone(payment, user, today):
    late = Payment.objects.create(project=payment.project, month=payments.month_start(payment.month - timedelta(days=100)))
    payments.record_statement(user, late, today - timedelta(days=90))
    payments.record_statement(user, payment, today)  # Only waiting, so it's left off.
    data = api_client(user).get(f"/api/projects/{payment.project_id}/payments/").json()
    listed = [e["payment"]["id"] for e in data["next"]]
    assert listed[0] == str(late.pk) and str(payment.pk) not in listed
    assert data["next"][0]["short"].endswith(" IPC")


def test_notes_files_and_due_dates_work_on_a_payment(payment, user, today):
    base = f"/api/projects/{payment.project_id}/payments/{payment.pk}"
    client = api_client(user)
    note = {"title": "Rang the Employer's accounts team", "occurred_on": today.isoformat(), "file": SimpleUploadedFile("call.txt", b"Paying Friday")}
    assert client.post(f"{base}/actions/", note, format="multipart").status_code == 201
    assert client.post(f"{base}/deadlines/", {"action": "Chase again", "start_date": today.isoformat(), "period_days": 3}, format="json").status_code == 201
    data = client.get(f"{base}/").json()
    assert data["timeline"][0]["files"][0]["filename"] == "call.txt"
    assert "Chase again" in [e["title"] for e in data["next"]]


def test_an_earlier_month_can_be_added_once(payment, user):
    client = api_client(user)
    for day in ("2026-03-01", "2026-03-20"):
        assert client.post(f"/api/projects/{payment.project_id}/payments/", {"month": day}, format="json").status_code == 201
    assert Payment.objects.filter(project=payment.project, month="2026-03-01").count() == 1


def test_a_remittance_email_never_hides_late_money(payment, user, today):
    from records.models import AISuggestion
    from tracking import suggestions

    payments.record_statement(user, payment, today - timedelta(days=60))
    payments.record_ipc(user, payment, today - timedelta(days=30), "400000")
    payments.record_invoice(user, payment, today - timedelta(days=30))
    suggestions.propose(None, AISuggestion.Type.PAYMENT_RECEIVED, sources=[], payment=payment, reason="This looks like a payment.")
    assert [i["kind"] for i in items(payment, user)] == ["money", "card"]
