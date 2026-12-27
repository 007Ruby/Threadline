"""What a variation adds to its event, through the API: what each action does, who can do it, and how it's undone."""
from datetime import date

import pytest

from conftest import api_client
from projects.models import ProjectMembership
from records import services
from tracking.models import Payment


@pytest.fixture
def client(project, user, colleague):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    ProjectMembership.objects.create(project=project, user=colleague, role="member")
    return api_client(user)


@pytest.fixture
def base(project):
    return f"/api/projects/{project.pk}/events/"


@pytest.fixture
def made(client, base):
    body = {"title": "Rooftop plant move", "type": "variation", "reference": "EI-038", "occurred_on": "2026-11-09"}
    return base + client.post(base, body, format="json").json()["id"] + "/"


def shown(client, made):
    return client.get(made).json()["variation"]


def test_every_step_goes_through_and_shows_on_the_trail(client, made):
    client.post(made + "variation/price/", {"sent_on": "2026-11-12", "amount": "310000", "days": 9}, format="json")
    data = client.post(made + "variation/answer/", {"answer": "less", "answered_on": "2026-12-24", "amount": "205000", "days": 0}, format="json").json()
    assert data["stage"] == "decide" and data["asked"] == {"amount": 310000.0, "days": 9, "on": "2026-11-12"} and data["agreed"]["amount"] == 205000.0
    assert [row["title"] for row in client.get(made).json()["timeline"]] == ["Not agreed", "Price and time: Rooftop plant move"]
    assert "difference" in {step["kind"] for step in client.get(made + "next/").json()["items"]}


@pytest.mark.parametrize(("action", "body", "undo"), [
    ("in-writing", {"in_writing": False}, {"in_writing": True}), ("notice-needed", {"needed": False}, {"needed": True}), ("accept-rest", {"accepted": True}, {"accepted": False}),
])
def test_each_choice_can_be_undone(client, made, action, body, undo):
    before = shown(client, made)
    assert client.post(f"{made}variation/{action}/", body, format="json").json() != before
    assert client.post(f"{made}variation/{action}/", undo, format="json").json() == before


def test_details_are_corrected_without_touching_the_rest(client, made):
    data = client.patch(made + "variation/", {"instructed_on": "2026-11-10"}, format="json").json()
    assert data["instructed_on"] == "2026-11-10" and data["reference"] == "EI-038" and client.get(made).json()["title"] == "Rooftop plant move"
    assert client.patch(made + "variation/", {"title": " "}, format="json").status_code == 400


def test_a_payments_statement_can_include_it(client, project, made):
    client.post(made + "variation/price/", {"sent_on": "2026-11-12", "amount": "310000", "days": 9}, format="json")
    client.post(made + "variation/answer/", {"answer": "agreed", "answered_on": "2026-12-24"}, format="json")
    payment = Payment.objects.create(project=project, month=date(2026, 12, 1))
    data = client.post(made + "variation/payment/", {"payment_id": str(payment.pk), "included": True}, format="json").json()
    assert data["payment"] == {"id": str(payment.pk), "month": "December 2026"} and data["stage"] == "finish"


def test_nothing_changes_while_it_is_in_the_bin(client, colleague, base, made):
    assert api_client(colleague).delete(made).status_code == 403 and client.delete(made).status_code == 204
    assert client.get(base).json() == [] and client.post(made + "variation/claim/").status_code == 404


def test_its_own_letters_are_marked_beside_a_notice(client, made):
    letter = {"title": "Confirming your instruction", "sent_on": "2026-11-10"}
    for kind in ("confirmation", "notice"):
        assert client.post(made + "sent/", {**letter, "kind": kind}, format="json").status_code == 201
    client.patch(made, {"type": "access_delay"}, format="json")
    assert client.post(made + "sent/", {**letter, "kind": "confirmation"}, format="json").status_code == 400


def test_an_event_of_another_type_or_project_has_no_variation(client, project, user, base, other_project):
    crane = services.create_event(user, project, title="Crane breakdown", type="other")
    theirs = services.create_event(other_project.owner, other_project, title="Theirs", type="variation")
    assert shown(client, f"{base}{crane.pk}/") is None
    for event in (crane, theirs):
        assert client.post(f"{base}{event.pk}/variation/claim/").status_code == 404
