"""The second practice project: its own contract, added only when asked."""
from io import StringIO

import pytest
from django.core.management import call_command
from django.test import override_settings

from core import practice_clinic, practice_data
from projects.models import Project
from tracking import contract_dates
from tracking.models import ContractDate

pytestmark = pytest.mark.django_db


def seed(**options):
    with override_settings(DEBUG=True):
        call_command("seed_practice", username="oid-1", email="ruby@gmail.example", stdout=StringIO(), **options)


@pytest.fixture
def both(user):
    seed(every_step=True)
    return list(Project.objects.filter(owner=user).order_by("name"))


@pytest.fixture
def clinic(both):
    return next(project for project in both if project.name == practice_clinic.PROJECT["name"])


def test_its_contract_says_every_period_it_gives(clinic):
    from records.quotes import quote_in, states_period

    dates = list(ContractDate.objects.filter(project=clinic).select_related("source_chunk"))
    assert {contract_dates.status(date) for date in dates} == {"confirmed", "to_check", "change_suggested"} and any(date.target for date in dates)
    for date in dates:
        if date.source_quote:
            assert quote_in(date.source_chunk.text, date.source_quote), date.rule
            assert date.state != "period" or states_period(date.source_quote, date.period_days), date.rule


def test_its_added_only_when_asked_and_reset_removes_both(user):
    names = lambda: set(Project.objects.filter(owner=user).values_list("name", flat=True))  # noqa: E731
    seed()
    assert names() == {practice_data.PROJECT["name"]}  # So new emails aren't asked which project they belong to.
    seed(reset=True, every_step=True)
    assert len(names()) == 2
    seed(reset=True, every_step=True)
    assert Project.objects.filter(owner=user).count() == 2
    seed(reset=True)
    assert names() == {practice_data.PROJECT["name"]}


def test_a_newer_contract_is_waiting_to_be_checked(clinic):
    from contracts.services import check_data, waiting

    found = check_data(waiting(clinic))
    assert found["replaces"] and "Page 2 had almost no text" in found["warnings"][0]
