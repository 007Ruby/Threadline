"""What's next once a claim is rejected, said in this contract's terms, with nothing assumed."""
from datetime import date, timedelta

import pytest
from django.utils import timezone

from tracking import disputes, whats_next
from tracking.models import ContractDate, DisputeRoute
from tracking.test_claim_outcomes import act, claimed  # noqa: F401
from tracking.test_disputes import period, route
from tracking.today import today_for

REJECTED = date(2026, 11, 20)


def step(issue, user, kind):
    return next((s for s in whats_next.for_event(issue.event, user)["items"] if s["kind"] == kind), None)


def raised(issue, user, on=None):
    act(user, issue, "dispute", on_date=str(REJECTED))
    act(user, issue, "dispute-step", step="raised", on_date=str(on or timezone.localdate()))


def test_a_rejection_offers_every_way_on(claimed, user):  # noqa: F811
    act(user, claimed, "reject", on_date=str(REJECTED), agreed_days=6)
    found = step(claimed, user, "rejected")
    assert found["title"] == "The Engineer rejected your claim. What now?" and not found["waiting"]
    assert found["text"].startswith("They agreed 6 days and rejected the rest on 20 November. You can keep talking to them, dispute it or accept it.")
    assert found["chase"]["title"] == "Claim" and step(claimed, user, "outcome") is None  # Keep talking: follow up, or be reminded.


def test_keeping_talking_leaves_it_until_the_day_you_chose(claimed, user):  # noqa: F811
    act(user, claimed, "aware", on_date="2026-09-20")
    act(user, claimed, "reject", on_date=str(REJECTED))
    claimed.detailed_claim.chase_on = timezone.localdate() + timedelta(days=5)
    claimed.detailed_claim.save()
    assert step(claimed, user, "rejected")["waiting"] and not any(i.get("event") for i in today_for(claimed.project, user)["items"])
    period(claimed, "dispute_raise", 28, "claim_rejected")
    disputes.sync(claimed, user)
    assert step(claimed, user, "rejected")["waiting"] is False  # The contract's time to dispute would run out first.


def test_with_no_steps_known_it_asks_and_points_to_the_contract(claimed, user):  # noqa: F811
    act(user, claimed, "dispute", on_date=str(REJECTED))
    assert step(claimed, user, "dispute")["text"].startswith("Your contract's dispute clause says how.") and step(claimed, user, "dispute_route")
    act(user, claimed, "dispute-step", step="raised", on_date=str(timezone.localdate()))
    assert step(claimed, user, "dispute")["waiting"] and step(claimed, user, "dispute_route")


@pytest.mark.parametrize(("decider", "words"), [("board", "Waiting for the dispute board to decide"), ("engineer", "Waiting for the Engineer to decide")])
def test_whoever_the_contract_names_decides(claimed, user, decider, words):  # noqa: F811
    route(claimed, "decision", "final", decider=decider, final="court")
    act(user, claimed, "dispute", on_date=str(REJECTED))
    assert step(claimed, user, "dispute")["text"].startswith("Refer it to the")
    act(user, claimed, "dispute-step", step="raised", on_date=str(timezone.localdate()))
    found = step(claimed, user, "dispute")
    assert found["title"] == words and found["waiting"] and found["final"] == "court"


def test_a_decision_can_be_objected_to_in_time(claimed, user):  # noqa: F811
    route(claimed, "decision", "talks", "final", decider="board")
    period(claimed, "dispute_objection", 28, "dispute_decided")
    raised(claimed, user)
    act(user, claimed, "dispute-step", step="decided", on_date=str(timezone.localdate()))
    found = step(claimed, user, "dispute")
    assert found["title"] == "The dispute board has decided. Do you accept it?" and "gives you until" in found["text"] and found["due_date"] == timezone.localdate() + timedelta(days=28)


def test_talks_say_when_they_end_and_where_it_goes_next(claimed, user):  # noqa: F811
    route(claimed, "notice", "talks", "final")
    period(claimed, "dispute_talks", 30, "dispute_raised")
    raised(claimed, user)
    assert "After that, it can go to arbitration." in step(claimed, user, "dispute")["text"]
    raised(claimed, user, timezone.localdate() - timedelta(days=31))
    assert step(claimed, user, "dispute")["title"] == "It can now go to arbitration"


def test_a_period_nobody_accepted_is_asked_about_when_its_needed(claimed, user):  # noqa: F811
    route(claimed, "notice", "talks", "final")
    ContractDate.objects.create(project=claimed.project, rule="dispute_talks", suggested={"state": "period", "period_days": 30, "counted_from": "dispute_raised"})
    raised(claimed, user)
    assert step(claimed, user, "contract_date")["rule"] == "dispute_talks" and step(claimed, user, "dispute")["text"] == "Your contract asks you both to try to settle it first."


def test_the_thread_shows_only_this_contracts_steps(claimed, user):  # noqa: F811
    route(claimed, "notice", "talks", "final")
    period(claimed, "dispute_talks", 30, "dispute_raised")
    assert whats_next.for_event(claimed.event, user)["dispute"] is None
    raised(claimed, user)
    found = whats_next.for_event(claimed.event, user)["dispute"]["steps"]
    assert [(s["label"], s["done"]) for s in found] == [("Dispute raised", True), ("Settlement talks", False), ("Arbitration", False)]
    assert found[1]["due"] == timezone.localdate() + timedelta(days=30)
    DisputeRoute.objects.update(steps=["decision", "final"], decider="board")
    assert [s["label"] for s in whats_next.for_event(claimed.event, user)["dispute"]["steps"]] == ["Referred", "Decision", "Arbitration"]


def test_every_step_links_to_the_contracts_clause(claimed, user):  # noqa: F811
    route(claimed, "notice", "talks", "final")
    DisputeRoute.objects.update(source_label="20.6 Arbitration", source_quote="settled amicably")
    raised(claimed, user)
    assert step(claimed, user, "dispute")["clause"]["label"] == "20.6 Arbitration"


def test_the_chatbot_knows_how_far_it_has_got(claimed, user):  # noqa: F811
    raised(claimed, user, REJECTED)
    assert disputes.words(claimed) == "Its rejected claim is in dispute: raised on 2026-11-20."
