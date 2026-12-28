"""What an event needs from the day it's opened: a first step for its cause, and a notice counted from becoming aware."""
from datetime import date

import pytest
from django.utils import timezone

from conftest import api_client
from projects.models import ProjectMembership
from records.models import AISuggestion, Event
from records.selectors import calendar_month
from records.services import create_event, create_manual_item, file_item, update_event
from tracking import issues, sending, suggestions, variations, whats_next
from tracking.models import ContractDate

AWARE = date(2026, 12, 3)


@pytest.fixture(autouse=True)
def on_the_day(monkeypatch):
    monkeypatch.setattr(timezone, "localdate", lambda *args: date(2026, 12, 26))


@pytest.fixture
def notice_rule(project, user):
    return ContractDate.objects.create(project=project, rule="notice", state="period", period_days=28, day_basis="calendar", counted_from="aware",
                                       confirmed_by=user, source_label="Sub-Clause 20.1", source_quote="within 28 days")


@pytest.fixture
def opened(project, user, notice_rule):
    def make(kind="access_delay", **fields):
        return create_event(user, project, title="North gate shut", type=kind, **{"aware_on": AWARE, **fields})
    return make


def steps(event, user):
    event.refresh_from_db()
    return {step["kind"]: step for step in whats_next.for_event(event, user)["items"]}


@pytest.mark.parametrize(("kind", "first"), [
    ("access_delay", "Tell the Engineer you can't get in"), ("information_delay", "Ask the Engineer for what's missing"),
    ("site_conditions", "Tell the Engineer what you found"),
])
def test_each_cause_starts_with_its_own_step_and_a_notice(opened, user, kind, first):
    found = steps(opened(kind), user)
    assert found["first"]["title"] == first and found["first"]["document"] == "rfi"
    assert found["protect"]["due_date"] == date(2026, 12, 31) and found["protect"]["why"]["start"] == AWARE
    assert "You became aware of this on 3 December." in found["protect"]["text"]


def test_other_waits_for_a_record_that_says_it_costs_something(opened, user):
    assert steps(opened("other", type_name="Storm damage"), user) == {}


def test_a_notice_doesnt_wait_for_negotiation(opened, user):
    event = opened("variation")
    variations.record_price(user, event.variation, date(2026, 12, 10), "90000", 6)
    assert steps(event, user)["protect"]["due_date"] == date(2026, 12, 31)
    variations.record_answer(user, event.variation, "agreed", date(2026, 12, 20))
    assert "protect" not in steps(event, user)


def test_a_variation_counts_from_being_told_unless_you_knew_before(opened, user):
    event = opened("variation", aware_on=None)
    variations.change(user, event.variation, instructed_on=date(2026, 12, 10))
    assert steps(event, user)["protect"]["due_date"] == date(2027, 1, 7)
    update_event(user, event, aware_on=AWARE)
    assert steps(event, user)["protect"]["due_date"] == date(2026, 12, 31)


def test_a_question_that_becomes_a_variation_keeps_its_earlier_date(opened, user):
    event = opened("information_delay")
    update_event(user, event, type="variation", change={"instructed_on": date(2026, 12, 20)})
    assert steps(event, user)["protect"]["due_date"] == date(2026, 12, 31)


def test_without_a_confirmed_period_theres_no_date_and_its_asked(opened, user, notice_rule):
    ContractDate.objects.filter(pk=notice_rule.pk).update(confirmed_by=None)
    found = steps(opened(), user)
    assert found["protect"]["due_date"] is None and found["contract_date"]["rule"] == "notice"


def test_a_contract_that_asks_for_no_notice_gets_no_prompt(opened, user, notice_rule):
    ContractDate.objects.filter(pk=notice_rule.pk).update(state="not_found", period_days=None)
    assert "protect" not in steps(opened(), user)


def test_both_can_be_turned_down_and_asked_again(opened, project, user):
    ProjectMembership.objects.create(project=project, user=user, role="member")
    event, client = opened(), api_client(user)
    url = f"/api/projects/{project.pk}/events/{event.pk}/"
    client.patch(url, {"notice_not_needed": True, "first_step_not_needed": True}, format="json")
    assert steps(event, user) == {} and client.get(url).json()["notice_not_needed"]
    client.patch(url, {"notice_not_needed": False}, format="json")
    assert list(steps(event, user)) == ["protect"]


def test_a_new_cause_asks_again(opened, user):
    event = opened()
    update_event(user, event, notice_not_needed=True, first_step_not_needed=True)
    update_event(user, event, type="site_conditions")
    assert {"first", "protect"} <= set(steps(event, user))


def test_sending_each_one_moves_it_on_without_asking_the_date_again(opened, project, user):
    event = opened()
    sending.mark_sent(user, project, kind="rfi", title="North gate", sent_on=date(2026, 12, 4), event=event)
    sending.mark_sent(user, project, kind="notice", title="Notice", sent_on=date(2026, 12, 5), event=event)
    found = steps(event, user)
    assert {"answer", "want_claim"} <= set(found) and not {"first", "protect", "aware"} & set(found)
    assert issues.first_aware(event) == event.issues.get(kind="notice").aware_on == AWARE


def test_a_suggestion_with_evidence_shows_in_its_place(opened, project, user):
    event = opened()
    item = create_manual_item(user, project, "Gate shut", "The north gate is locked and we can't get in.", AWARE)
    file_item(user, item, [event])
    source = [{"item_id": str(item.pk), "quote": "The north gate is locked"}]
    card = suggestions.propose(event, AISuggestion.Type.NOTICE_NEEDED, sources=source)
    found = steps(event, user)
    assert found["card"]["card"]["type"] == "notice_needed" and "protect" not in found
    suggestions.dismiss(user, card, "not_required")
    assert "protect" not in steps(event, user)  # Turned down once is enough.


def test_its_date_is_on_the_calendar_until_its_a_due_date(opened, project, user):
    event = opened()
    labels = [entry["label"] for entry in calendar_month(project, 2026, 12, user)["2026-12-31"]["entries"]]
    assert labels == ["Due: North gate shut: give notice"]
    update_event(user, event, status=Event.Status.CLOSED)
    assert "2026-12-31" not in calendar_month(project, 2026, 12, user)


@pytest.mark.parametrize(("kind", "still"), [("site_conditions", False), ("information_delay", True)])
def test_a_notice_tells_the_engineer_but_doesnt_ask_for_a_drawing(opened, project, user, kind, still):
    event = opened(kind)
    sending.mark_sent(user, project, kind="notice", title="Notice", sent_on=date(2026, 12, 5), event=event)
    assert ("first" in steps(event, user)) is still


def test_without_a_day_it_asks_for_one(opened, user):
    event = opened(aware_on=None)
    step = steps(event, user)["protect"]
    assert step["due_date"] is None and "Say when you became aware" in step["text"]
