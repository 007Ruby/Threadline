"""The contract's own periods for disputes. Each contract sets different ones, so none is assumed."""
from tracking.models import Milestone
from tracking.prefill import validate
from tracking.rules import BY_KEY, STARTS, sentence

TALKS = "cannot be settled amicably within thirty (30) days of a Party's written notice of dispute"


class Passage:
    text, chunk_id, part, heading = f"Any dispute which {TALKS} shall be referred to arbitration.", "c1", "Particular Conditions", "20.6 Arbitration"


def test_each_step_can_have_its_own_period():
    assert {BY_KEY[key].start for key in ("dispute_raise", "dispute_decision", "dispute_objection", "dispute_talks")} == {"claim_rejected", "dispute_raised", "dispute_decided"}
    assert set(STARTS) >= {"dispute_objected"}  # Talks can count from the objection, when the contract says so.
    assert sentence("dispute_objection", 28, "calendar", "dispute_decided") == "Your contract says objections to a decision are due within 28 days of the decision on the dispute."


def test_a_period_is_only_taken_from_the_contracts_words():
    proposal = {"rule": "dispute_talks", "state": "period", "period_days": 30, "counted_from": "dispute_raised", "clause": "C1", "quote": TALKS}
    assert validate(proposal, {"C1": Passage})["period_days"] == 30
    assert validate({**proposal, "period_days": 56}, {"C1": Passage}) is None  # The standard form's number isn't this contract's.


def test_a_dispute_has_its_own_milestones():
    assert {"dispute_raised", "dispute_decided", "dispute_objected", "dispute_final"} <= set(Milestone.Kind.values)
