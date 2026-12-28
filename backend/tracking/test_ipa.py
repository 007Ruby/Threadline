"""The monthly IPA: what it reminds you to include, what it leaves out, and what being late lets you do."""
from datetime import timedelta

import pytest

from tracking import payments
from tracking.models import Issue, Payment, PaymentLine
from tracking.test_payment_next import items, payment, post, today  # noqa: F401

pytestmark = pytest.mark.django_db
CLAUSE = {"chunk_id": "c", "label": "Conditions, 14.8", "quote": "interest on overdue amounts"}


def send(user, payment, days_ago, today):  # noqa: F811
    payments.record_statement(user, payment, today - timedelta(days=days_ago), "500000")


def this_month(user, payment, today):  # noqa: F811
    return payments.start_month(user, payment.project, today)


def said(payment, user):  # noqa: F811
    return [line["text"] for line in items(payment, user)[0]["remember"]]


def test_work_left_out_is_asked_for_once(payment, user, today):  # noqa: F811
    send(user, payment, 20, today)
    payments.record_ipc(user, payment, today - timedelta(days=2), "400000", [{"kind": "refused", "amount": "90000"}])
    line = PaymentLine.objects.get(payment=payment)
    payments.decide_refused(user, line, "ask_later")
    current = this_month(user, payment, today)
    assert "Include the AED 90,000 left out" in said(current, user)[0]
    send(user, current, 0, today)
    line.refresh_from_db()
    assert line.asked_again_in == current
    following = payments.start_month(user, payment.project, today + timedelta(days=32))
    assert not any("90,000" in text for text in said(following, user))


def test_a_month_never_certified_goes_in_again(payment, user, today):  # noqa: F811
    send(user, payment, 40, today)
    [waiting] = items(payment, user)
    assert waiting["can_claim"] and "Your next IPA covers this work too." in waiting["text"]
    assert said(this_month(user, payment, today), user) == [f"Include {payment.month:%B}'s work again, as the Engineer hasn't certified it."]


def test_overdue_money_is_never_asked_for_again(payment, user, today):  # noqa: F811
    send(user, payment, 70, today)
    payments.record_ipc(user, payment, today - timedelta(days=40), "400000")
    [text] = said(this_month(user, payment, today), user)
    assert text.startswith("Leave out the overdue AED 400,000 for") and "ask the Employer" in text


def test_interest_is_only_offered_when_the_contract_allows_it(payment, user, today, monkeypatch):  # noqa: F811
    send(user, payment, 70, today)
    payments.record_ipc(user, payment, today - timedelta(days=40), "400000")
    payments.record_receipt(user, payment, today - timedelta(days=1), "400000")
    current = this_month(user, payment, today)
    kinds = lambda: [step["kind"] for step in items(current, user)]  # noqa: E731
    assert kinds() == ["statement"]
    monkeypatch.setattr(payments, "interest_clause", lambda project: CLAUSE)
    assert kinds() == ["statement", "interest"]
    late = {"late_ids": [str(payment.pk)]}
    for included in (True, False):
        assert post(user, current, "interest", {**late, "included": included}).status_code == 200
        assert kinds() == ["statement"]
        post(user, current, "interest", {**late, "included": None})  # Undo.
        assert kinds() == ["statement", "interest"]
    assert post(user, payment, "interest", {"late_ids": [str(current.pk)], "included": True}).status_code == 400


@pytest.mark.parametrize("words,allowed", [
    ("The Contractor shall be entitled to receive financing charges compounded monthly on the amount unpaid.", True),
    ("The Employer shall pay interest at 5% a year on any overdue amount.", True),
    ("The Contractor shall not be entitled to interest on late payments.", False),
    ("The Employer shall pay the amount certified.", False),
])
def test_the_contracts_own_words_decide_about_interest(words, allowed):
    found = payments.allows_interest(words)
    assert bool(found) is allowed and (not found or found in words)


def test_a_late_payment_can_start_a_claim(payment, user, today):  # noqa: F811
    send(user, payment, 10, today)
    assert post(user, payment, "claim-late", {}).status_code == 400  # Nothing is late yet.
    Payment.objects.filter(pk=payment.pk).update(certified_on=today - timedelta(days=5), certified_amount=400000)
    sent = payments.statement(payment)
    sent.sent_on = today - timedelta(days=60)
    sent.save()
    assert post(user, payment, "claim-late", {}).status_code == 200
    payment.refresh_from_db()
    notice = Issue.objects.get(event=payment.event, kind="notice")
    assert payment.event.type_name == "Late payment" and notice.aware_on == today - timedelta(days=3)
    assert not items(payment, user)[-1].get("can_claim")
