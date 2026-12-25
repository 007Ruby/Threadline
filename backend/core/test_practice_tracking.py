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

pytestmark = pytest.mark.django_db


@pytest.fixture
def seeded(user):
    with override_settings(DEBUG=True):
        call_command("seed_practice", username=user.username, email="ruby@gmail.example", stdout=StringIO())
    return Project.objects.get(owner=user, name=practice.PROJECT["name"])


def test_every_card_kind_is_there_to_try(seeded):
    pending = set(AISuggestion.objects.filter(project=seeded, status="pending").values_list("type", flat=True))
    assert pending >= set(suggestions.KINDS)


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
