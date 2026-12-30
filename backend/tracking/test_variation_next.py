"""What a variation needs next, and never more than it needs."""
from datetime import date, timedelta

import pytest
from django.utils import timezone

from records import services
from tracking import issues, payments, variations, whats_next
from tracking.models import ContractDate, Payment
from tracking.today import today_for

TODAY = date(2026, 12, 26)


@pytest.fixture(autouse=True)
def on_the_day(monkeypatch):
    monkeypatch.setattr(timezone, "localdate", lambda *args: TODAY)


@pytest.fixture
def rules(project, user):
    for rule, state, days, start, basis in (("notice", "period", 28, "aware", "calendar"), ("verbal_confirmation", "period", 2, "instructed", "working"),
                                            ("variation_price", "no_fixed_period", None, "instructed", "calendar"), ("variation_reply", "not_found", None, "price_sent", "calendar")):
        ContractDate.objects.create(project=project, rule=rule, state=state, period_days=days, day_basis=basis, counted_from=start, confirmed_by=user, source_label=f"Clause for {rule}", source_quote="…")


@pytest.fixture
def variation(project, user, rules):
    return variations.add(user, project, "Podium waterproofing", reference="EI-044", instructed_on=date(2026, 12, 14))


def steps(variation, user):
    variation.refresh_from_db()
    return {step["kind"]: step for step in whats_next.for_event(variation.event, user)["items"]}


def test_a_verbal_instruction_is_confirmed_in_the_contracts_time(project, user, rules):
    verbal = variations.add(user, project, "Door hardware", instructed_on=date(2026, 12, 24), in_writing=False)
    step = steps(verbal, user)["instruction"]
    assert step["due_date"] == date(2026, 12, 28) and step["why"]["clause"]["label"] == "Clause for verbal_confirmation"
    assert step["document"] == "confirmation" and step["progress"] == {"state": "new"}
    variations.set_in_writing(user, verbal, True)
    assert "instruction" not in steps(verbal, user)


def test_a_silent_contract_gives_no_date_and_says_so(variation, user):
    step = steps(variation, user)["price"]
    assert step["due_date"] is None and step["text"].endswith("Your contract gives no fixed time for this.")


def test_unanswered_time_is_protected_by_a_notice(variation, user):
    variations.record_price(user, variation, date(2026, 12, 18), "90000", 6)
    found = steps(variation, user)
    assert found["protect"]["title"] == "Protect your right to the 6 extra days" and found["protect"]["due_date"] == date(2027, 1, 11)
    assert found["reply"]["waiting"] and found["reply"]["holder"] == "engineer" and "You asked for AED 90,000 and 6 days." in found["reply"]["text"]
    assert list(found)[0] == "protect"
    issues.start(user, variation.event, "notice")
    assert "protect" not in steps(variation, user)


@pytest.mark.parametrize("reason", ["no time", "declined", "no such clause"])
def test_no_notice_is_suggested_when_none_is_needed(variation, user, project, reason):
    if reason == "no time":
        variations.record_price(user, variation, date(2026, 12, 18), "90000", 0)
    elif reason == "declined":
        services.update_event(user, variation.event, notice_not_needed=True)
    else:
        ContractDate.objects.filter(project=project, rule="notice").update(state="not_found", period_days=None)
    assert "protect" not in steps(variation, user)


def test_a_late_notice_says_what_it_may_cost(project, user, rules):
    old = variations.add(user, project, "Lobby stone", instructed_on=date(2026, 11, 1))
    assert "can cost you the claim" in steps(old, user)["protect"]["text"]


def test_less_than_asked_for_is_a_choice(variation, user):
    variations.record_price(user, variation, date(2026, 12, 18), "310000", 9)
    variations.record_answer(user, variation, "less", date(2026, 12, 24), "205000", 0)
    step = steps(variation, user)["difference"]
    assert step["text"].startswith("You asked for AED 310,000 and 9 days. They agreed AED 205,000 and no extra time.") and step["paid_anyway"] == "205000.00"
    variations.record_answer(user, variation, "less", date(2026, 12, 24))
    assert "They didn't agree any of it." in steps(variation, user)["difference"]["text"]


def test_an_unread_period_is_asked_about_where_it_is_needed(project, user):
    found = variations.add(user, project, "Podium waterproofing", instructed_on=date(2026, 12, 14))
    assert steps(found, user)["contract_date"]["rule"] == "notice"
    ContractDate.objects.create(project=project, rule="notice", state="period", period_days=28, counted_from="aware", confirmed_by=user)
    assert "contract_date" not in steps(found, user)  # Nothing was read about prices, so there's nothing to accept.
    ContractDate.objects.create(project=project, rule="variation_price", suggested={"state": "no_fixed_period", "quote": "…"})
    assert steps(found, user)["contract_date"]["rule"] == "variation_price"


def test_agreed_money_is_offered_on_the_next_statement(variation, user, project):
    variations.record_price(user, variation, date(2026, 12, 18), "90000", 6)
    variations.record_answer(user, variation, "agreed", date(2026, 12, 24))
    assert steps(variation, user)["in_payments"]["waiting"]
    december = Payment.objects.create(project=project, month=date(2026, 12, 1))
    [step] = [s for s in whats_next.for_payment(december, user)["items"] if s["kind"] == "variation"]
    assert step["title"] == "Include the AED 90,000 agreed for “Podium waterproofing”?" and step["variation"]["id"] == str(variation.pk)
    variations.ask_for(user, december, variation, True)
    assert steps(variation, user)["close"]["title"] == "Close this event?"
    assert not any(s["kind"] == "variation" for s in whats_next.for_payment(december, user)["items"])
    assert payments.stage(december) == "statement_due"


def test_the_next_ipa_asks_about_the_rest(variation, user, project):
    variations.record_price(user, variation, date(2026, 12, 18), "90000", 0)
    variations.record_answer(user, variation, "agreed", date(2026, 12, 20))
    november, december = (Payment.objects.create(project=project, month=date(2026, month, 1)) for month in (11, 12))
    asked = lambda payment: [s for s in whats_next.for_payment(payment, user)["items"] if s["kind"] == "variation"]  # noqa: E731
    variations.ask_for(user, november, variation, True, part=True)
    assert asked(november) == []
    payments.record_statement(user, november, date(2026, 12, 21))
    [step] = asked(december)
    assert step["title"] == "Include more of the AED 90,000 agreed for “Podium waterproofing”?" and step["text"].startswith("Part of it was in the November IPA.")
    assert steps(variation, user)["in_payments"]["title"] == "The rest of the AED 90,000 is still to ask for"
    assert steps(variation, user)["in_payments"]["text"].startswith("Part of it was in the November 2026 IPA.")


def test_today_leaves_out_what_is_only_waiting(variation, user, project):
    variations.record_price(user, variation, date(2026, 12, 18), "90000", 0)
    here = lambda: [row for row in today_for(project, user)["items"] if "event" in row]  # noqa: E731
    assert here() == []
    sent = variations.price(variation)
    sent.chase_on = TODAY - timedelta(days=1)
    sent.save()
    [row] = here()
    assert row["title"] == "Follow up on your price?" and row["event"]["title"] == "Podium waterproofing" and row["more"] == 0
