"""A variation from being told about it to being paid, with every step correctable."""
from datetime import date
from decimal import Decimal

import pytest
from rest_framework.exceptions import ValidationError

from records import services
from records.models import Event
from tracking import payments, variations
from tracking.linked_claims import came_from
from tracking.models import ContractDate, Issue, Payment, SentRecord


@pytest.fixture
def variation(project, user):
    return variations.add(user, project, "Rooftop plant move", reference="EI-038", instructed_on=date(2026, 11, 9))


def answered(user, variation, answer="less", amount="205000", days=0):
    variations.record_price(user, variation, date(2026, 11, 12), "310000", 9)
    return variations.record_answer(user, variation, answer, date(2026, 12, 24), amount, days)


def test_it_moves_on_with_what_is_recorded(user, project):
    found = variations.add(user, project, "Door hardware", instructed_on=date(2026, 12, 23), in_writing=False)
    assert variations.stage(found) == "verbal" and found.file.milestones.get().kind == "instructed"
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


def test_claiming_the_rest_opens_one_linked_event(user, variation):
    answered(user, variation)
    event = variations.claim(user, variation)
    assert variations.claim(user, variation) == event and event.title == "Rooftop plant move: claim"
    assert event.issues.get().kind == Issue.Kind.NOTICE and event.issues.get().aware_on == date(2026, 12, 24)
    assert came_from(event) == {"kind": "variation", "title": "Rooftop plant move", "link": f"/variations/{variation.pk}"}
    assert variations.status(variation) == "Not agreed, claimed in an event"
    services.bin_event(user, event)
    variation.refresh_from_db()
    assert variations.stage(variation) == "decide"


def test_a_notice_before_any_answer_counts_from_the_instruction(user, variation):
    event = variations.claim(user, variation)
    assert event.issues.get().aware_on == date(2026, 11, 9) and variations.unanswered_notice(variation) is False


@pytest.mark.parametrize("settled", ["no days", "not needed", "agreed"])
def test_a_notice_is_only_asked_about_while_it_might_matter(user, variation, settled):
    assert variations.unanswered_notice(variation)
    if settled == "no days":
        variations.record_price(user, variation, date(2026, 11, 12), "310000", 0)
    elif settled == "not needed":
        variations.need_notice(user, variation, False)
    else:
        answered(user, variation, "agreed")
    assert not variations.unanswered_notice(variation)


def test_a_new_price_starts_the_wait_again_and_keeps_the_old_one(user, variation):
    answered(user, variation)
    variations.record_price(user, variation, date(2026, 12, 26), "250000", 4)
    assert variations.stage(variation) == "answer" and variation.answer == "" and variation.asked_amount == 250000
    assert variation.file.sent_records.filter(kind=SentRecord.Kind.PRICE).count() == 2
    assert not variation.file.milestones.filter(kind="variation_less", undone_at__isnull=True).exists()


def test_agreed_money_goes_in_the_next_statement_only(user, project, variation):
    answered(user, variation, "agreed", None, None)
    november, december = (Payment.objects.create(project=project, month=date(2026, month, 1)) for month in (11, 12))
    assert variations.to_ask_for(november) == [variation] and variations.to_ask_for(december) == []
    payments.record_statement(user, november, date(2026, 12, 2))
    assert variations.to_ask_for(december) == [variation]
    variations.ask_for(user, december, variation, True)
    assert variations.to_ask_for(december) == [] and variations.stage(variation) == "finish"
    with pytest.raises(ValidationError):
        variations.clear_answer(user, variation)  # It's in a statement, so that comes out first.
    variations.ask_for(user, december, variation, False)
    assert variations.stage(variation) == "statement"


def test_what_was_recorded_can_be_corrected(user, variation):
    answered(user, variation)
    variations.change_price(user, variation, date(2026, 11, 13), "300000", "8")
    assert variations.price(variation).sent_on == date(2026, 11, 13) and variation.asked_days == 8
    variations.change(user, variation, instructed_on=date(2026, 11, 8), title="Rooftop plant and duct move")
    assert Event.files.get(pk=variation.file_id).title == "Rooftop plant and duct move"
    for wrong in ({"days": "two"}, {"amount": "-5"}):
        with pytest.raises(ValidationError):
            variations.change_price(user, variation, date(2026, 11, 13), **wrong)


def test_dates_come_only_from_confirmed_contract_dates(user, project, variation):
    assert variations.explain(variation, "variation_price") is None
    ContractDate.objects.create(project=project, rule="variation_price", state="period", period_days=14, counted_from="instructed", confirmed_by=user, source_label="13.3", source_quote="within 14 days")
    found = variations.explain(variation, "variation_price")
    assert found["due"] == date(2026, 11, 23) and found["clause"]["label"] == "13.3"


def test_closing_can_be_undone(user, variation):
    variations.set_closed(user, variation, True)
    assert variations.stage(variation) == "closed" and Event.files.get(pk=variation.file_id).status == "closed"
    assert list(variations.for_filing(variation.project)) == []
    variations.set_closed(user, variation, False)
    assert variations.stage(variation) == "price"


def test_its_words_hold_everything_recorded(user, variation):
    answered(user, variation)
    assert variations.words(variation) == (
        "EI-038: Rooftop plant move: Not agreed. Instructed on 2026-11-09, in writing. Price sent on 2026-11-12, asking for AED 310,000 and 9 days. "
        "The Engineer answered on 2026-12-24, agreeing AED 205,000 and no extra time.")
