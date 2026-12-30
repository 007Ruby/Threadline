"""What's next once a claim is rejected, and how quiet it goes once it's in dispute."""
from datetime import date, timedelta

import pytest
from django.utils import timezone

from tracking import disputes, whats_next
from tracking.models import ContractDate, Milestone
from tracking.rules import BY_KEY, STARTS, sentence
from tracking.test_claim_outcomes import act, claimed  # noqa: F401
from tracking.test_disputes import period
from tracking.today import today_for

REJECTED = date(2026, 11, 20)


def step(issue, user, kind):
    return next((s for s in whats_next.for_event(issue.event, user)["items"] if s["kind"] == kind), None)


def test_a_rejection_offers_every_way_on(claimed, user):  # noqa: F811
    act(user, claimed, "reject", on_date=str(REJECTED), agreed_days=6)
    found = step(claimed, user, "rejected")
    assert found["title"] == "The Engineer rejected your claim. What now?" and not found["waiting"]
    assert found["text"] == "They agreed 6 days and rejected the rest on 20 November. You can accept it, keep talking or challenge it."
    assert found["chase"]["title"] == "Claim" and step(claimed, user, "outcome") is None  # Keep talking: follow up, or be reminded.


def test_keeping_talking_leaves_it_until_the_day_you_chose(claimed, user):  # noqa: F811
    act(user, claimed, "aware", on_date="2026-09-20")
    act(user, claimed, "reject", on_date=str(REJECTED))
    claimed.detailed_claim.chase_on = timezone.localdate() + timedelta(days=5)
    claimed.detailed_claim.save()
    assert step(claimed, user, "rejected")["waiting"] and not any(i.get("event") for i in today_for(claimed.project, user)["items"])
    period(claimed, "dispute_raise", 28, "claim_rejected")
    disputes.sync(claimed, user)
    assert step(claimed, user, "rejected")["waiting"] is False  # The time to challenge would run out first.


def test_the_last_day_to_challenge_shows_when_the_contract_sets_one(claimed, user):  # noqa: F811
    today = timezone.localdate()
    period(claimed, "dispute_raise", 28, "claim_rejected")
    act(user, claimed, "reject", on_date=str(today - timedelta(days=20)))
    found = step(claimed, user, "rejected")
    assert "Your contract gives you until" in found["text"] and found["due_date"] == today + timedelta(days=8)
    act(user, claimed, "reject", on_date=str(today - timedelta(days=40)))
    assert "so get advice now" in step(claimed, user, "rejected")["text"]


def test_a_period_nobody_accepted_is_asked_about_when_its_needed(claimed, user):  # noqa: F811
    ContractDate.objects.create(project=claimed.project, rule="dispute_raise", suggested={"state": "period", "period_days": 28, "counted_from": "claim_rejected"})
    act(user, claimed, "reject", on_date=str(REJECTED))
    assert step(claimed, user, "contract_date")["rule"] == "dispute_raise"


def test_once_in_dispute_it_goes_quiet(claimed, user):  # noqa: F811
    act(user, claimed, "aware", on_date="2026-09-20")
    act(user, claimed, "dispute", on_date=str(REJECTED + timedelta(days=5)), rejected_on=str(REJECTED), note="Al Reem Legal has it.")
    found = step(claimed, user, "in_dispute")
    assert found["title"] == "In dispute since 25 November" and found["waiting"] and found["due_date"] is None
    assert found["text"] == "Threadline doesn't track dispute deadlines. Check these with your lawyer. Al Reem Legal has it."
    assert step(claimed, user, "rejected") is None and not any(i.get("event") for i in today_for(claimed.project, user)["items"])


def test_the_chatbot_knows_its_in_dispute(claimed, user):  # noqa: F811
    act(user, claimed, "dispute", on_date=str(REJECTED))
    assert disputes.words(claimed) == "Its rejected claim has been in dispute since 2026-11-20."


def test_no_steps_inside_a_dispute_are_kept():
    assert [key for key in BY_KEY if "dispute" in key] == ["dispute_raise"] and not any("dispute" in key for key in STARTS)
    assert [kind for kind in Milestone.Kind.values if "dispute" in kind] == ["in_dispute"]
    assert sentence("dispute_raise", 28, "calendar", "claim_rejected") == "Your contract says challenges to a rejected claim are due within 28 days of the Engineer rejecting the claim."
