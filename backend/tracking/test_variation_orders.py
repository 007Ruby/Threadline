"""Notice, then one of three replies. A proposal waits for an order, and only an order lets the work start."""
from datetime import date, timedelta

import pytest
from django.utils import timezone

from conftest import api_client
from projects.models import ProjectMembership
from records import services
from tracking import event_next, payments, sending, variations, whats_next
from tracking.models import Payment

TODAY = timezone.localdate


@pytest.fixture
def add(project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")

    def make(title="Roof garden", days=10, **more):
        return variations.add(user, project, title, instructed_on=TODAY() - timedelta(days=days), **more)

    return make


def answer(user, variation, answer, status=200, **body):
    url = f"/api/projects/{variation.project_id}/events/{variation.event_id}/variation/answer/"
    response = api_client(user).post(url, {"answer": answer, "answered_on": str(TODAY()), **body}, format="json")
    assert response.status_code == status, response.json()
    variation.refresh_from_db()
    return response.json()


def kinds(variation, user):
    return {s["kind"]: s for s in whats_next.for_event(variation.event, user)["items"]}


def test_one_you_noticed_starts_with_the_notice_then_asks_what_they_say(add, user):
    found = add(began="noticed")
    steps = kinds(found, user)
    assert "It tells the Engineer you think this is a change" in steps["protect"]["text"] and "price" not in steps
    assert steps["accepted"]["title"] == "Do they accept it's a variation?" and not steps["accepted"]["waiting"]
    sending.mark_sent(user, found.project, kind="notice", title="Notice", sent_on=TODAY(), event=found.event)
    assert kinds(found, user)["accepted"]["waiting"] and kinds(found, user)["accepted"]["holder"] == "engineer"


@pytest.mark.parametrize(("said", "step"), [("not_variation", "not_variation"), ("cancelled", "cancelled"), ("proposal", "price")])
def test_the_three_replies_each_lead_somewhere(add, user, said, step):
    found = add(began="noticed")
    answer(user, found, said)
    assert step in kinds(found, user) and "accepted" not in kinds(found, user)


def test_a_proposal_says_not_to_start_until_its_ordered(add, user):
    found = add(began="requested")
    assert variations.on_hold(found) and not event_next.notice_needed(found.event)  # Nothing's ordered, so there's nothing to protect.
    assert kinds(found, user)["price"]["title"] == "Send your proposal" and "No variation order yet. Starting before it arrives may risk" in kinds(found, user)["price"]["text"]
    variations.record_price(user, found, TODAY(), "310000", 6)
    waiting = kinds(found, user)["reply"]
    assert waiting["title"] == "Waiting for the variation order" and "No variation order yet. Starting before it arrives may risk" in waiting["text"]
    answer(user, found, "order", number="VO-07", amount="310000", days=6)
    assert not variations.on_hold(found) and found.answer == "agreed" and found.order_number == "VO-07"
    assert "Starting before" not in str(kinds(found, user))


def test_an_order_for_less_changes_only_what_it_gives(add, user):
    found = add(began="requested")
    variations.record_price(user, found, TODAY(), "310000", 6)
    answer(user, found, "order", number="VO-08", amount="250000", days=6)
    assert found.answer == "less" and (found.agreed_amount, found.agreed_days) == (250000, 6)
    assert "difference" in kinds(found, user)


def test_the_work_can_be_ordered_before_its_price_is_agreed(add, user):
    found = add()
    answer(user, found, "order", number="VO-09")
    assert not found.answer and variations.status(found) == "Ordered, price not agreed yet"
    assert kinds(found, user)["price"]["text"].startswith("VO-09 lets you start, but its price isn't agreed yet.")


def test_an_order_after_a_price_has_to_say_what_it_gives(add, user):
    found = add()
    variations.record_price(user, found, TODAY(), "310000", 6)
    assert "amount" in answer(user, found, "order", status=400, number="VO-10")


def test_the_same_order_cant_be_recorded_twice(add, user):
    first, second = add(), add("Smart meters")
    answer(user, first, "order", number="VO-07")
    assert answer(user, second, "order", status=400, number="VO 7")["number"] == "VO 7 is already recorded on \u201cRoof garden\u201d."
    answer(user, first, "order", number="VO-07")  # Recording it again on its own event only corrects it.


def test_changes_to_a_proposal_ask_for_a_new_one(add, user):
    found = add(began="requested")
    answer(user, found, "revise", status=400)  # Nothing has been sent yet.
    variations.record_price(user, found, TODAY() - timedelta(days=3), "310000", 6)
    answer(user, found, "revise")
    assert kinds(found, user)["price"]["title"] == "Send a changed proposal" and variations.stage(found) == "price"
    variations.record_price(user, found, TODAY(), "280000", 6)
    found.refresh_from_db()
    assert variations.stage(found) == "answer" and found.event.sent_records.filter(kind="price").count() == 2


def test_agreeing_without_an_order_asks_for_one(add, user):
    instructed, found = add("Fire doors"), add(began="noticed")
    variations.record_price(user, instructed, TODAY(), "76000", 0)
    answer(user, instructed, "agreed")
    assert "order" not in kinds(instructed, user)  # The written instruction it began with already ordered it.
    variations.record_price(user, found, TODAY(), "310000", 6)
    answer(user, found, "agreed")
    assert "The contract only changes once it does." in kinds(found, user)["order"]["text"] and "close" not in kinds(found, user)
    answer(user, found, "order", number="VO-11")
    assert "order" not in kinds(found, user) and found.agreed_amount == 310000  # What was agreed stays.


def test_an_order_can_be_taken_off(add, user):
    found = add(began="noticed")
    answer(user, found, "order", number="VO-12", amount="5000")
    api_client(user).post(f"/api/projects/{found.project_id}/events/{found.event_id}/variation/order-clear/", {}, format="json")
    found.refresh_from_db()
    assert found.ordered_on is None and found.answer == "agreed" and variations.order_awaited(found)


def test_its_money_goes_into_the_next_payment(add, user, project):
    month = Payment.objects.create(project=project, month=date(2026, 12, 1))
    found = add(began="requested")
    variations.record_price(user, found, TODAY(), "310000", 6)
    answer(user, found, "order", number="VO-07", amount="310000", days=6)
    assert variations.to_ask_for(month) == [found] and payments.ZERO < variations.owed(found)


def test_a_new_event_says_how_it_began(add, user, project):
    add()
    url = f"/api/projects/{project.pk}/events/"
    body = {"title": "Lobby stone", "type": "variation", "began": "requested", "instructed_on": "2026-12-01"}
    made = api_client(user).post(url, body, format="json").json()
    found = services.Event.objects.get(pk=made["id"]).variation
    assert found.began == "requested" and found.proposal_asked_on == date(2026, 12, 1)
    assert api_client(user).post(url, {**body, "began": "guessed"}, format="json").status_code == 400
