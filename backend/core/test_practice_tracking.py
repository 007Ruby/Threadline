"""The practice project has one card of every kind, contract dates, issues and payments to try by hand."""
from io import StringIO

import pytest
from django.core.management import call_command
from django.test import override_settings

from accounts.models import User
from core import practice_data as practice
from projects.models import Project
from records.models import AISuggestion
from tracking import suggestions
from tracking.models import ContractDate, Issue, Payment

T = AISuggestion.Type


pytestmark = pytest.mark.django_db


@pytest.fixture
def seeded(user):
    with override_settings(DEBUG=True):
        call_command("seed_practice", username=user.username, email="ruby@gmail.example", stdout=StringIO())
    return Project.objects.get(owner=user, name=practice.PROJECT["name"])


def test_every_card_kind_is_there_to_try(seeded):
    pending = set(AISuggestion.objects.filter(project=seeded, status="pending").values_list("type", flat=True))
    assert pending >= set(suggestions.KINDS) - {T.VARIATION_PRICED, T.VARIATION_ANSWERED}  # Practice variations come next.


def test_every_card_quotes_real_words(seeded):
    from records.attachments import item_text
    from records.models import Item
    from records.quotes import quote_in

    for card in AISuggestion.objects.filter(project=seeded, type__in=suggestions.CARD_TYPES):
        for source in card.sources:
            assert not source["quote"] or quote_in(item_text(Item.objects.get(pk=source["item_id"])), source["quote"])


def test_contract_dates_show_confirmed_and_to_check_rows(seeded):
    rows = {date.rule: date for date in ContractDate.objects.filter(project=seeded)}
    assert len(rows) == 12 and rows["notice"].confirmed and rows["notice"].period_days == 28
    assert rows["tax_invoice"].state == "not_found" and not rows["termination_notice"].confirmed


def test_issues_and_payments_are_at_different_steps(seeded):
    assert Issue.objects.filter(project=seeded).count() >= 5
    assert Payment.objects.filter(project=seeded).count() >= 4


def test_noor_sees_the_shared_cards(seeded):
    noor = User.objects.get(username="noor")
    visible = {s.type for s in suggestions.pending(seeded, noor)}
    assert "notice_needed" in visible and "rfi_needed" in visible


def test_the_contractors_own_crane_gets_no_notice_but_withheld_access_does(seeded):
    cards = AISuggestion.objects.filter(project=seeded, type="notice_needed")
    assert [card.event.title for card in cards] == ["South laydown area not handed over (practice)"]


def test_every_clause_on_a_card_is_really_in_the_contract(seeded):
    from contracts.models import ContractChunk
    from records.quotes import quote_in

    clauses = [c for card in AISuggestion.objects.filter(project=seeded, type__in=suggestions.CARD_TYPES)
               for c in (card.clause, card.payload.get("entitlement")) if c]
    assert len(clauses) >= 4
    for clause in clauses:
        assert quote_in(ContractChunk.objects.get(pk=clause["chunk_id"]).text, clause["quote"])


def test_every_practice_period_is_in_the_contract(seeded):
    """Nothing is made up: a number of days is quoted from the contract, and where it's silent the row says so."""
    from records.quotes import quote_in, states_period

    rows = list(ContractDate.objects.filter(project=seeded).select_related("source_chunk"))
    for date in rows:
        assert not date.entered_by_hand and date.target is None
        if date.source_quote:
            assert date.source_chunk and quote_in(date.source_chunk.text, date.source_quote), date.rule
        if date.state == "period":
            assert states_period(date.source_quote, date.period_days), date.rule
    assert {date.rule for date in rows if date.state == "period"} == {"notice", "detailed_claim", "ipc", "payment", "suspension_notice"}


def test_an_unanswered_question_is_ready_to_chase_but_not_late(seeded):
    from tracking.today import today_for

    row = next(row for row in today_for(seeded, seeded.owner)["items"] if row.get("event", {}).get("title", "").startswith("Hoarding"))
    assert row["title"] == "Follow up on your RFI?" and not row["overdue"]


def test_small_updates_say_what_theyre_about(seeded):
    from tracking.today import today_for

    [update] = [u for u in today_for(seeded, seeded.owner)["small"] if u["kind"] == "suggestion"]
    assert update["title"] == "Has “RFI-31 hoarding line” been answered?" and update["sources"][0]["quote"]


def test_payment_health_has_a_history(seeded):
    from tracking import health

    months = [health.of_payment(p) for p in Payment.objects.filter(project=seeded, closed_on__isnull=False).order_by("month")]
    assert [(m["certification"]["days"], m["payment"]["days"]) for m in months] == [(0, -2), (5, 12), (-3, 18), (9, 24)]
