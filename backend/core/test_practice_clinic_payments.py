"""A payment at each step, and what each one is waiting for."""
import pytest

from core.test_practice_clinic import both, clinic  # noqa: F401
from tracking import payments
from tracking.models import Payment
from tracking.whats_next import for_payment

pytestmark = pytest.mark.django_db


def test_there_is_a_payment_at_every_stage(clinic):  # noqa: F811
    found = Payment.objects.filter(project=clinic)
    assert {payments.stage(p) for p in found} == {"statement_due", "waiting_ipc", "tax_invoice", "waiting_payment", "paid"}
    kinds = {step["kind"] for p in found for step in for_payment(p, clinic.owner)["items"]}
    assert kinds >= {"statement", "ipc", "invoice", "money", "unexplained", "paid", "fixed", "write"}


def test_refused_work_shows_each_decision(clinic):  # noqa: F811
    lines = [line for p in Payment.objects.filter(project=clinic) for line in p.lines.filter(kind="refused")]
    assert {line.decision for line in lines} == {"ask_later", "event", "accepted"}
