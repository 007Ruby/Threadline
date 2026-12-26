"""Reading the contract for its dates: by itself the first time, again on request, and honest about how it went."""
from datetime import timedelta
from pathlib import Path

import pytest
from django.utils import timezone

from conftest import api_client
from contracts.services import ingest_contract
from core.ai import AINotConfigured, AIServiceError, FakeProvider
from projects.models import ProjectMembership
from tracking.models import ContractDate, ContractReading
from tracking.rules import BY_KEY

FIXTURE = Path(__file__).resolve().parent.parent / "contracts" / "fixtures" / "sama_buildco_contract.pdf"


def url(project, suffix=""):
    return f"/api/projects/{project.pk}/contract-dates/{suffix}"


@pytest.fixture
def old_contract(project, user):
    """A contract added before Threadline read contracts for their dates."""
    ingest_contract(user, project, FIXTURE.read_bytes(), "Contract")
    ContractReading.objects.all().delete()
    return project


def test_an_older_contract_is_read_the_first_time_the_dates_are_opened(manager_api, old_contract, monkeypatch, django_capture_on_commit_callbacks):
    calls = []
    monkeypatch.setattr("tracking.prefill.prefill_contract_dates", lambda pk: calls.append(pk))
    with django_capture_on_commit_callbacks(execute=True):
        assert manager_api.get(url(old_contract)).json()["reading"]["state"] == "reading"
        manager_api.get(url(old_contract))
    assert calls == [old_contract.pk]  # Once, however often the page is opened.


def test_without_a_contract_nothing_is_read(manager_api, project):
    reading = manager_api.get(url(project)).json()["reading"]
    assert reading["state"] is None and reading["has_contract"] is False


@pytest.mark.parametrize(("error", "state"), [(AINotConfigured("no key"), "not_set_up"), (AIServiceError("down"), "failed")])
def test_the_page_says_when_the_ai_could_not_read_it(manager_api, old_contract, monkeypatch, django_capture_on_commit_callbacks, error, state):
    class Broken(FakeProvider):
        def complete(self, instructions, input):
            raise error

    def provider():
        if isinstance(error, AINotConfigured):
            raise error
        return Broken()

    monkeypatch.setattr("tracking.prefill.get_provider", provider)
    with django_capture_on_commit_callbacks(execute=True):
        assert manager_api.post(url(old_contract, "check/")).status_code == 202
    assert manager_api.get(url(old_contract)).json()["reading"]["state"] == state


def test_a_reading_that_was_lost_can_be_started_again(manager_api, old_contract):
    reading = ContractReading.objects.create(project=old_contract, started_at=timezone.now() - timedelta(minutes=10), rules=list(BY_KEY))
    assert manager_api.get(url(old_contract)).json()["reading"]["state"] == "failed"
    manager_api.post(url(old_contract, "check/"))
    reading.refresh_from_db()
    assert timezone.now() - reading.started_at < timedelta(minutes=1)


def test_accept_all_confirms_only_the_unconfirmed(project, user, colleague):
    ProjectMembership.objects.create(project=project, user=colleague, role="member")
    values = {"state": "period", "period_days": 28, "day_basis": "calendar", "counted_from": "aware", "quote": "within 28 days"}
    ContractDate.objects.create(project=project, rule="notice", suggested=values)
    ContractDate.objects.create(project=project, rule="detailed_claim", state="period", period_days=42, counted_from="aware",
                                confirmed_by=user, suggested={**values, "period_days": 84})
    data = api_client(colleague).post(url(project, "agree-all/")).json()
    status = {row["rule"]: row["status"] for row in data["dates"]}
    assert status["notice"] == "confirmed" and status["detailed_claim"] == "change_suggested"
