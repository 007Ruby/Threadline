"""Variations through the API: what each action does, who can do it, and how it's undone."""
from datetime import date

import pytest

from conftest import api_client
from projects.models import ProjectMembership
from records.models import Event
from tracking.models import Payment, Variation


@pytest.fixture
def client(project, user, colleague):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    ProjectMembership.objects.create(project=project, user=colleague, role="member")
    return api_client(user)


@pytest.fixture
def base(project):
    return f"/api/projects/{project.pk}/variations/"


@pytest.fixture
def made(client, base):
    body = {"title": "Rooftop plant move", "reference": "EI-038", "instructed_on": "2026-11-09"}
    return base + client.post(base, body, format="json").json()["id"] + "/"


def test_every_step_goes_through_and_shows_on_the_trail(client, made):
    client.post(made + "price/", {"sent_on": "2026-11-12", "amount": "310000", "days": 9}, format="json")
    data = client.post(made + "answer/", {"answer": "less", "answered_on": "2026-12-24", "amount": "205000", "days": 0}, format="json").json()
    assert data["stage"] == "decide" and data["asked"] == {"amount": 310000.0, "days": 9, "on": "2026-11-12"} and data["agreed"]["amount"] == 205000.0
    assert [row["title"] for row in data["timeline"]] == ["Not agreed", "Price and time: Rooftop plant move"]
    assert data["next"]["items"][0]["kind"] == "difference"


def test_claiming_answers_with_the_event_to_open(client, project, made):
    event_id = client.post(made + "claim/").json()["event_id"]
    assert Event.objects.get(pk=event_id).title == "Rooftop plant move: claim"
    assert client.get(made).json()["event"]["id"] == event_id
    assert client.get(f"/api/projects/{project.pk}/events/{event_id}/").json()["came_from"]["kind"] == "variation"


@pytest.mark.parametrize(("action", "body", "undo"), [
    ("in-writing", {"in_writing": False}, {"in_writing": True}), ("notice-needed", {"needed": False}, {"needed": True}), ("accept-rest", {"accepted": True}, {"accepted": False}),
])
def test_each_choice_can_be_undone(client, made, action, body, undo):
    before = client.get(made).json()
    changed = client.post(made + action + "/", body, format="json").json()
    assert changed != before
    after = client.post(made + action + "/", undo, format="json").json()
    assert {k: after[k] for k in ("in_writing", "notice_not_needed", "rest_accepted")} == {k: before[k] for k in ("in_writing", "notice_not_needed", "rest_accepted")}


def test_details_are_corrected_without_touching_the_rest(client, made):
    data = client.patch(made, {"instructed_on": "2026-11-10"}, format="json").json()
    assert data["instructed_on"] == "2026-11-10" and data["title"] == "Rooftop plant move" and data["reference"] == "EI-038"
    assert client.patch(made, {"title": " "}, format="json").status_code == 400


def test_a_payments_statement_can_include_it(client, project, made):
    client.post(made + "price/", {"sent_on": "2026-11-12", "amount": "310000", "days": 9}, format="json")
    client.post(made + "answer/", {"answer": "agreed", "answered_on": "2026-12-24"}, format="json")
    payment = Payment.objects.create(project=project, month=date(2026, 12, 1))
    data = client.post(made + "payment/", {"payment_id": str(payment.pk), "included": True}, format="json").json()
    assert data["payment"] == {"id": str(payment.pk), "month": "December 2026"} and data["stage"] == "finish"


def test_it_goes_to_the_bin_and_back(client, colleague, project, base, made):
    assert api_client(colleague).delete(made).status_code == 403
    assert client.delete(made).status_code == 204 and client.get(base).json()["variations"] == []
    [binned] = client.get(f"/api/projects/{project.pk}/bin/").json()["events"]
    assert binned["title"] == "Rooftop plant move" and binned["variation_id"] in made
    assert client.post(made + "close/").status_code == 404  # Nothing changes while it's there.
    assert client.post(f"/api/projects/{project.pk}/events/{binned['id']}/restore/").status_code == 200
    assert len(client.get(base).json()["variations"]) == 1


def test_notes_dates_and_letters_are_added_as_on_an_event(client, made):
    assert client.post(made + "actions/", {"title": "Measured the roof", "occurred_on": "2026-11-10"}, format="json").status_code == 201
    assert client.post(made + "deadlines/", {"action": "Supplier's quote", "start_date": "2026-11-10", "period_days": 7}, format="json").status_code == 201
    letter = {"kind": "confirmation", "title": "Confirming your instruction", "sent_on": "2026-11-10"}
    assert client.post(made + "sent/", letter, format="json").status_code == 201
    assert client.post(made + "sent/", {**letter, "kind": "notice"}, format="json").status_code == 400
    assert len(client.get(made).json()["timeline"]) == 2


def test_another_project_cannot_reach_it(client, made, other_project):
    theirs = Variation.objects.create(project=other_project, title="Theirs")
    assert client.get(made.replace(made.split("/")[-2], str(theirs.pk))).status_code == 404
    assert api_client(other_project.owner).get(made).status_code in (403, 404)
