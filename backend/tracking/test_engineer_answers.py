"""Everything the Engineer can say about a change, and where each one leads."""
from datetime import date

import pytest
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from conftest import api_client
from projects.models import ProjectMembership
from tracking import milestones, sending, variations, whats_next
from tracking.models import ContractDate, Issue

ANSWERED = date(2026, 12, 20)


@pytest.fixture(autouse=True)
def on_the_day(monkeypatch):
    monkeypatch.setattr(timezone, "localdate", lambda *args: date(2026, 12, 26))


@pytest.fixture
def variation(project, user):
    ContractDate.objects.create(project=project, rule="notice", state="period", period_days=28, day_basis="calendar", counted_from="aware",
                                confirmed_by=user, source_label="Sub-Clause 20.1", source_quote="within 28 days")
    return variations.add(user, project, "Lobby stone", instructed_on=date(2026, 12, 3))


def steps(variation, user):
    variation.event.refresh_from_db()
    variation.refresh_from_db()
    return {step["kind"]: step for step in whats_next.for_event(variation.event, user)["items"]}


def say(user, variation, answer, **more):
    return variations.record_answer(user, variation, answer, ANSWERED, **more)


def test_not_a_variation_can_be_claimed_even_before_a_price_was_sent(variation, user):
    say(user, variation, "not_variation")
    found = steps(variation, user)
    assert found["not_variation"]["title"] == "The Engineer says this isn't a variation. What now?"
    assert found["protect"]["due_date"] == date(2026, 12, 31)  # Counted from being told, not from this answer.
    assert variations.status(variation) == "Not accepted as a variation"
    variations.claim(user, variation)
    assert variations.status(variation) == "Not accepted as a variation, and claimed" and variation.event.issues.get().wants_claim
    assert not {"not_variation", "protect", "price"} & set(steps(variation, user))


def test_a_cancelled_change_asks_what_it_already_cost(variation, user):
    say(user, variation, "cancelled", amount="500", days=2)
    assert variation.agreed_amount is None and "Did it already cost you time or money?" in steps(variation, user)["cancelled"]["title"]
    variations.accept_rest(user, variation, True)
    assert variations.status(variation) == "Not going ahead, nothing to claim" and list(steps(variation, user)) == ["close"]
    variations.accept_rest(user, variation, False)
    assert "cancelled" in steps(variation, user)


@pytest.mark.parametrize("answer", ["not_variation", "cancelled"])
def test_accepting_settles_the_notice_and_changing_your_mind_opens_it(variation, project, user, answer):
    sending.mark_sent(user, project, kind="notice", title="Notice", sent_on=date(2026, 12, 5), event=variation.event)
    say(user, variation, answer)
    assert "want_claim" not in steps(variation, user)  # The answer's own question asks the same.
    variations.accept_rest(user, variation, True)
    assert Issue.objects.get().outcome == "no_claim_needed"
    variations.accept_rest(user, variation, False)
    assert Issue.objects.get().outcome == ""


def test_still_discussing_keeps_waiting_and_moves_no_date(variation, user):
    variations.record_price(user, variation, date(2026, 12, 10), "90000", 6)
    before = steps(variation, user)["protect"]["due_date"]
    say(user, variation, "discussing")
    found = steps(variation, user)
    assert found["reply"]["title"] == "Still agreeing the price and time" and "keep running" in found["reply"]["text"]
    assert found["protect"]["due_date"] == before and variations.status(variation) == "Still being discussed"
    variations.record_price(user, variation, date(2026, 12, 22), "80000", 5)
    assert variations.status(variation) == "With the Engineer, to agree the price and time"


def test_keep_talking_takes_back_a_no(variation, user):
    variations.record_price(user, variation, date(2026, 12, 10), "90000", 6)
    say(user, variation, "not_variation")
    say(user, variation, "discussing")
    assert variation.answer == "" and milestones.current(variation.event, "variation_refused") is None and "reply" in steps(variation, user)


def test_something_else_is_a_note_and_changes_nothing(variation, user):
    before = steps(variation, user)
    with pytest.raises(ValidationError, match="Write what they said"):
        say(user, variation, "other", note=" ")
    say(user, variation, "other", note="They want three quotes first.")
    link = variation.event.item_links.get()
    assert link.item.body == "They want three quotes first." and link.item.occurred_at.date() == ANSWERED
    assert list(steps(variation, user)) == list(before) and variation.answer == ""


@pytest.mark.parametrize("answer", ["less", "not_variation", "cancelled"])
def test_a_new_price_starts_the_wait_again(variation, user, answer):
    variations.record_price(user, variation, date(2026, 12, 10), "90000", 6)
    say(user, variation, answer)
    variations.record_price(user, variation, date(2026, 12, 21), "80000", 5)
    assert variations.stage(variation) == "answer"


def test_changing_the_answer_leaves_one_on_the_trail(variation, project, user):
    ProjectMembership.objects.create(project=project, user=user, role="member")
    client, url = api_client(user), f"/api/projects/{project.pk}/events/{variation.event_id}/"
    for answer in ("not_variation", "cancelled", "agreed"):
        client.post(f"{url}variation/answer/", {"answer": answer, "answered_on": "2026-12-20"}, format="json")
    assert [row["title"] for row in client.get(url).json()["timeline"]] == ["Price and time agreed"]
    assert client.post(f"{url}variation/answer/", {"answer": "perhaps", "answered_on": "2026-12-20"}, format="json").status_code == 400


def test_the_chatbot_and_drafts_are_told_what_was_said(variation, user):
    say(user, variation, "not_variation")
    assert "saying it isn't a variation" in variations.words(variation)
