import json
from pathlib import Path

import pytest

from contracts.models import ContractChunk, ContractPart
from contracts.search import current_chunks
from contracts.services import ingest_contract
from core.ai import AIServiceError, FakeProvider
from projects.models import ProjectMembership
from tracking import contract_dates
from tracking.models import AIProblem, ContractDate
from tracking.prefill import suggest_contract_dates

FIXTURE = Path(__file__).resolve().parent.parent / "contracts" / "fixtures" / "sama_buildco_contract.pdf"
QUOTE = "not later than 28 days after it became aware"


class Scripted(FakeProvider):
    def __init__(self, dates):
        self.dates, self.calls = dates, []

    def complete(self, instructions, input):
        self.calls.append(input)
        if isinstance(self.dates, Exception):
            raise self.dates
        return json.dumps({"dates": self.dates})


@pytest.fixture
def contract(project, user):
    ingest_contract(user, project, FIXTURE.read_bytes(), "Contract")
    return project


def clause_key(provider, ref="20.1"):
    for line in provider.calls[0].splitlines():
        if line.startswith("[C") and f"{ref} " in line:
            return line[1:line.index("]")]
    raise AssertionError(f"{ref} wasn't offered")


def run(project, *dates):
    probe = Scripted([])
    suggest_contract_dates(project, probe)
    key = clause_key(probe)
    filled = [{**d, "clause": key} if d.get("clause") == "KEY" else d for d in dates]
    suggest_contract_dates(project, Scripted(filled))


def notice(**overrides):
    return {"rule": "notice", "state": "period", "clause": "KEY", "quote": QUOTE, "period_days": 28,
            "day_basis": "calendar", "counted_from": "aware", "reason": "Clause 20.1 sets it.", **overrides}


def stored(project, rule="notice"):
    return ContractDate.objects.filter(project=project, rule=rule).first()


def nothing_accepted(project):
    """The number the AI gave is thrown away. The row points at the contract's own clause, for a person to pick."""
    suggested = stored(project).suggested
    assert suggested["state"] == "not_found" and suggested["period_days"] is None
    assert any(clause["days"] == 28 and "20.1" in clause["label"] for clause in suggested["check"]["clauses"])


def test_a_quoted_period_is_suggested(contract):
    run(contract, notice())
    date = stored(contract)
    assert date.suggested["period_days"] == 28 and date.suggested["quote"] == QUOTE and "20.1" in date.suggested["label"]
    assert not date.confirmed  # Never used until a person agrees.


def test_a_misquote_is_dropped(contract):
    run(contract, notice(quote="within 14 days of the event"))
    nothing_accepted(contract)
    assert AIProblem.objects.get().problem == "misquoted"


def test_a_quote_without_the_number_is_dropped(contract):
    run(contract, notice(period_days=14))
    nothing_accepted(contract)
    assert AIProblem.objects.get().problem == "wrong_number"


def test_the_wrong_kind_of_day_is_dropped(contract):
    run(contract, notice(day_basis="working"))
    nothing_accepted(contract)
    assert AIProblem.objects.get().problem == "wrong_days"


def test_not_found_is_its_own_state(contract):
    run(contract, {"rule": "tax_invoice", "state": "not_found", "reason": "No clause."})
    assert stored(contract, "tax_invoice").suggested["state"] == "not_found"


def test_no_fixed_period_still_needs_a_real_quote(contract):
    run(contract, {"rule": "rfi_reply", "state": "no_fixed_period", "clause": "KEY", "quote": "made up words"})
    assert AIProblem.objects.get().problem == "misquoted" and stored(contract, "rfi_reply") is None


def test_a_confirmed_rule_only_gains_a_suggested_change(contract, user):
    ContractDate.objects.create(project=contract, rule="notice", state="period", period_days=28, counted_from="aware", confirmed_by=user)
    run(contract, notice())
    assert stored(contract).suggested == {}
    run(contract, notice(counted_from="notice_sent"))
    date = stored(contract)
    assert date.period_days == 28 and date.suggested["counted_from"] == "notice_sent"


def test_an_ai_failure_stores_nothing(contract):
    assert suggest_contract_dates(contract, Scripted(AIServiceError("down"))) == 0


def test_a_typed_period_gains_its_clause_once_the_contract_is_read(contract, user):
    ContractDate.objects.create(project=contract, rule="notice", state="period", period_days=28, counted_from="aware", confirmed_by=user, entered_by_hand=True)
    run(contract, notice(period_days=28))
    date = stored(contract)
    assert date.entered_by is None and date.clause["quote"] == QUOTE


def test_a_typed_period_the_contract_disagrees_with_stays_typed(contract, user):
    ContractDate.objects.create(project=contract, rule="notice", state="period", period_days=14, counted_from="aware", confirmed_by=user, entered_by_hand=True)
    run(contract, notice())
    date = stored(contract)
    assert date.entered_by and date.period_days == 14 and date.clause["quote"] == QUOTE


def test_a_clause_to_check_is_picked_by_a_person_and_never_by_accept_all(contract, user):
    ProjectMembership.objects.get_or_create(project=contract, user=user, defaults={"role": "manager"})
    run(contract, {"rule": "notice", "state": "not_found"})
    assert contract_dates.agree_all(user, contract) == []
    clause = next(c for c in stored(contract).suggested["check"]["clauses"] if c["days"] == 28)
    contract_dates.agree(user, contract, "notice", pick=clause["chunk_id"])
    date = stored(contract)
    assert date.confirmed and date.period_days == 28 and "28 days" in date.source_quote and not date.entered_by_hand


def test_a_higher_ranked_part_that_disagrees_is_shown_beside_it(contract, user):
    read = next(c for c in current_chunks(contract).filter(clause_refs__contains=["20.1"]) if QUOTE in " ".join(c.text.split()))
    ContractPart.objects.filter(pk=read.part_id).update(precedence_rank=5)
    top = ContractPart.objects.create(project=contract, document=read.part.document, name="Letter of Acceptance", position=0, precedence_rank=1)
    ContractChunk.objects.create(version=read.version, part=top, position=0, heading="20.1 Notice of claim", clause_refs=["20.1"],
                                 text="The Contractor shall give notice of any claim within 14 days of becoming aware of it.")
    probe = Scripted([])
    suggest_contract_dates(contract, probe)
    key = next(line[1:line.index("]")] for line in probe.calls[0].splitlines() if line.startswith("[C") and read.heading in line and "Letter" not in line)
    suggest_contract_dates(contract, Scripted([notice(clause=key)]))
    found = stored(contract).suggested
    assert found["period_days"] == 28 and [c["days"] for c in found["check"]["clauses"]] == [14]
    assert contract_dates.agree_all(user, contract) == []
    contract_dates.agree(user, contract, "notice", pick=found["check"]["clauses"][0]["chunk_id"])
    assert stored(contract).period_days == 14
