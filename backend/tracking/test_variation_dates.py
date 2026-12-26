"""The contract's own periods for variations, read the same way as every other date."""
import pytest
from django.utils import timezone

from conftest import api_client
from projects.models import ProjectMembership
from tracking.models import ContractDate, ContractReading
from tracking.prefill import read_once, validate
from tracking.rules import BY_KEY, RULES, sentence

VERBAL = "oral instructions shall be confirmed in writing within two (2) Business Days"


class Passage:
    text, chunk_id, part, heading = f"Instructions shall be given in writing; {VERBAL}.", "c1", "General Conditions", "3.3 Instructions of the Engineer"


def test_a_period_is_only_taken_from_the_contracts_words():
    proposal = {"rule": "verbal_confirmation", "state": "period", "period_days": 2, "day_basis": "working", "counted_from": "instructed", "clause": "C1", "quote": VERBAL}
    assert validate(proposal, {"C1": Passage})["period_days"] == 2
    assert validate({**proposal, "period_days": 7}, {"C1": Passage}) is None
    assert validate({**proposal, "quote": "within two (2) weeks"}, {"C1": Passage}) is None


def test_each_reads_as_a_plain_question():
    assert sentence("variation_price", 14, "calendar", "instructed") == "Your contract says prices for variations are due within 14 days of being told to make the change."


def test_nothing_is_assumed_until_someone_accepts_it(project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    rows = {row["rule"]: row for row in api_client(user).get(f"/api/projects/{project.pk}/contract-dates/").json()["dates"]}
    assert {rows[key]["status"] for key in ("verbal_confirmation", "variation_price", "variation_reply")} == {"empty"}


@pytest.mark.parametrize(("known", "read"), [(["notice", "ipc"], True), (list(BY_KEY), False)])
def test_a_contract_read_before_a_rule_existed_is_read_again(project, monkeypatch, known, read):
    ContractReading.objects.create(project=project, state="done", started_at=timezone.now().replace(year=2025), rules=known)
    ContractDate.objects.create(project=project, rule="notice", state="period", period_days=28)
    started = []
    monkeypatch.setattr("tracking.prefill.current_chunks", lambda p: ContractDate.objects.filter(project=p))  # Stands for "has a contract".
    monkeypatch.setattr("tracking.prefill.run_after_commit", lambda *args: started.append(args))
    read_once(project)
    assert bool(started) is read
    assert not read or set(ContractReading.objects.get().rules) == {rule.key for rule in RULES}
