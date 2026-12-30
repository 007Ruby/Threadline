"""A variation from being told about it to being paid, with every step correctable."""
from datetime import date
from decimal import Decimal

import pytest
from rest_framework.exceptions import ValidationError

from records import services
from tracking import issues, payments, variations
from tracking.models import ContractDate, Issue, Payment, SentRecord


@pytest.fixture
def variation(project, user):
    return variations.add(user, project, "Rooftop plant move", reference="EI-038", instructed_on=date(2026, 11, 9))


def answered(user, variation, answer="less", amount="205000", days=0):
    variations.record_price(user, variation, date(2026, 11, 12), "310000", 9)
    return variations.record_answer(user, variation, answer, date(2026, 12, 24), amount, days)


def test_it_moves_on_with_what_is_recorded(user, project):
    found = variations.add(user, project, "Door hardware", instructed_on=date(2026, 12, 23), in_writing=False)
    assert variations.stage(found) == "verbal" and found.event.milestones.get().kind == "instructed"
    variations.set_in_writing(user, found, True)
    assert variations.stage(found) == "price"
    variations.record_price(user, found, date(2026, 12, 24), "40000", 2)
    assert variations.stage(found) == "answer" and found.asked_days == 2
    variations.record_answer(user, found, "agreed", date(2026, 12, 26))
    assert found.agreed_amount == Decimal("40000.00") and found.agreed_days == 2  # Agreed means all of it.
    assert variations.stage(found) == "statement"


def test_the_price_can_be_recorded_before_anything_is_in_writing(user, project):
    found = variations.add(user, project, "Door hardware", in_writing=False)
    variations.record_price(user, found, date(2026, 12, 24))
    assert variations.stage(found) == "answer"


def test_not_agreed_waits_for_a_decision(user, variation):
    answered(user, variation)
    assert variations.stage(variation) == "decide" and variations.status(variation) == "Not agreed"
    variations.accept_rest(user, variation, True)
    assert variations.stage(variation) == "statement" and variations.owed(variation) == 205000
    variations.accept_rest(user, variation, False)
    assert variations.stage(variation) == "decide"


def test_claiming_the_rest_stays_on_the_same_event(user, variation):
    answered(user, variation)
    issue = variations.claim(user, variation)
    assert variations.claim(user, variation) == issue and issue.event == variation.event
    assert issue.kind == Issue.Kind.NOTICE and issue.wants_claim and issue.aware_on == date(2026, 11, 9)
    assert variations.status(variation) == "Not agreed, and claimed" and variations.stage(variation) == "statement"


def test_a_notice_alone_is_not_a_claim(user, variation):
    issues.start(user, variation.event, Issue.Kind.NOTICE)
    assert variations.unanswered_notice(variation) is False
    answered(user, variation)
    assert not variations.claimed(variation) and variations.stage(variation) == "decide"


@pytest.mark.parametrize("settled", ["no days", "agreed"])
def test_a_notice_is_only_asked_about_while_it_might_matter(user, variation, settled):
    assert variations.unanswered_notice(variation)
    if settled == "no days":
        variations.record_price(user, variation, date(2026, 11, 12), "310000", 0)
    else:
        answered(user, variation, "agreed")
    assert not variations.unanswered_notice(variation)


def test_a_new_price_starts_the_wait_again_and_keeps_the_old_one(user, variation):
    answered(user, variation)
    variations.record_price(user, variation, date(2026, 12, 26), "250000", 4)
    assert variations.stage(variation) == "answer" and variation.answer == "" and variation.asked_amount == 250000
    assert variation.event.sent_records.filter(kind=SentRecord.Kind.PRICE).count() == 2
    assert not variation.event.milestones.filter(kind="variation_less", undone_at__isnull=True).exists()


def test_agreed_money_goes_in_the_next_statement_only(user, project, variation):
    answered(user, variation, "agreed", None, None)
    november, december = (Payment.objects.create(project=project, month=date(2026, month, 1)) for month in (11, 12))
    assert variations.to_ask_for(november) == [variation] and variations.to_ask_for(december) == []
    payments.record_statement(user, november, date(2026, 12, 2))
    assert variations.to_ask_for(december) == [variation]
    variations.ask_for(user, december, variation, True)
    assert variations.to_ask_for(december) == [] and variations.stage(variation) == "finish"
    with pytest.raises(ValidationError):
        variations.clear_answer(user, variation)  # It's in an IPA, so that comes out first.
    variations.ask_for(user, december, variation, False)
    assert variations.stage(variation) == "statement"


def test_part_of_it_in_one_ipa_leaves_the_rest_for_the_next(user, project, variation):
    answered(user, variation, "agreed", None, None)
    november, december = (Payment.objects.create(project=project, month=date(2026, month, 1)) for month in (11, 12))
    variations.ask_for(user, november, variation, True, part=True)
    assert variations.to_ask_for(november) == [] and variations.stage(variation) == "statement"
    assert variations.data(variation)["part_payments"] == [{"id": str(november.pk), "month": "November 2026"}]
    with pytest.raises(ValidationError):
        variations.clear_answer(user, variation)
    payments.record_statement(user, november, date(2026, 12, 2))
    assert variations.to_ask_for(december) == [variation]
    variations.ask_for(user, december, variation, True)
    assert variations.stage(variation) == "finish" and "The rest of its money is in" in variations.words(variation)
    # Taking one month back leaves the other alone.
    variations.ask_for(user, november, variation, False)
    assert variations.stage(variation) == "finish" and variations.parts(variation) == []
    variations.ask_for(user, december, variation, True, part=True)  # Changed from all of it to part of it.
    assert variations.parts(variation) == [december]


def test_what_was_recorded_can_be_corrected(user, variation):
    answered(user, variation)
    variations.change_price(user, variation, date(2026, 11, 13), "300000", "8")
    assert variations.price(variation).sent_on == date(2026, 11, 13) and variation.asked_days == 8
    variations.change(user, variation, instructed_on=date(2026, 11, 8), title="Rooftop plant and duct move")
    assert variation.event.title == "Rooftop plant and duct move"
    for wrong in ({"days": "two"}, {"amount": "-5"}):
        with pytest.raises(ValidationError):
            variations.change_price(user, variation, date(2026, 11, 13), **wrong)


def test_dates_come_only_from_confirmed_contract_dates(user, project, variation):
    assert variations.explain(variation, "variation_price") is None
    ContractDate.objects.create(project=project, rule="variation_price", state="period", period_days=14, counted_from="instructed", confirmed_by=user, source_label="13.3", source_quote="within 14 days")
    found = variations.explain(variation, "variation_price")
    assert found["due"] == date(2026, 11, 23) and found["clause"]["label"] == "13.3"


def test_closing_can_be_undone(user, variation):
    services.update_event(user, variation.event, status="closed")
    assert variations.stage(variation) == "closed" and list(variations.for_filing(variation.project)) == []
    services.update_event(user, variation.event, status="open")
    assert variations.stage(variation) == "price"


def test_its_words_hold_everything_recorded(user, variation):
    answered(user, variation)
    assert variations.words(variation) == (
        "EI-038: Rooftop plant move: Not agreed. Instructed on 2026-11-09, in writing. Price sent on 2026-11-12, asking for AED 310,000 and 9 days. "
        "The Engineer answered on 2026-12-24, agreeing AED 205,000 and no extra time.")
