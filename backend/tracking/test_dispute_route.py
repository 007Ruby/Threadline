"""How a dispute is settled comes from the contract, with its own words, and a person accepts or changes it."""
import json

import pytest

from conftest import api_client
from contracts.models import ContractChunk
from projects.models import ProjectMembership
from tracking import dispute_route
from tracking.models import DisputeRoute

QUOTE = "Any dispute which cannot be settled amicably within thirty (30) days of a Party's written notice of dispute, shall be referred to arbitration"
FULL = "A dispute may be referred to the DAB. The board shall give its decision within 84 days. If not settled amicably, it shall be finally settled by arbitration."


class Passage:
    def __init__(self, text):
        self.text, self.chunk_id, self.part, self.heading = text, "11111111-1111-1111-1111-111111111111", "Particular Conditions", "20.6 Arbitration"


def proposal(**changes):
    return {"steps": ["notice", "talks", "final"], "final": "arbitration", "clause": "C1", "quote": QUOTE, "reason": "The dispute board is deleted.", **changes}


@pytest.fixture
def manager(project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    return api_client(user)


@pytest.fixture
def member(project, colleague):
    ProjectMembership.objects.create(project=project, user=colleague, role="member")
    return api_client(colleague)


def url(project, action=""):
    return f"/api/projects/{project.pk}/dispute-route/{action}"


def test_only_steps_the_clause_speaks_of_are_kept():
    clauses = {"C1": Passage(QUOTE + ".")}
    assert dispute_route.read(proposal(), clauses)["steps"] == ["notice", "talks", "final"]
    # The standard form has a dispute board. This contract's clause doesn't, so it's dropped.
    assert dispute_route.read(proposal(steps=["decision", "talks", "final"], decider="board"), clauses)["steps"] == ["talks", "final"]
    assert dispute_route.read(proposal(quote="Disputes go to the board"), clauses) is None
    assert dispute_route.read(proposal(final="court"), clauses)["final"] == ""


def test_another_contract_gives_other_steps():
    read = dispute_route.read(proposal(steps=["decision", "talks", "final"], decider="board", quote="The board shall give its decision within 84 days"), {"C1": Passage(FULL)})
    assert dispute_route.labels(read) == ["A dispute board decides it", "Talks to settle it", "Arbitration"]


def test_nothing_is_used_until_someone_accepts_it(project, user, member):
    dispute_route.suggest(project, proposal(), {"C1": Passage(QUOTE)})
    assert dispute_route.confirmed(project) is None
    data = member.get(url(project)).json()
    assert data["status"] == "to_check" and data["suggested"]["clause"]["quote"] == QUOTE and data["route"] is None
    data = member.post(url(project, "agree/")).json()
    assert data["status"] == "confirmed" and data["route"]["labels"] == ["A written notice of dispute", "Talks to settle it", "Arbitration"]
    assert data["clause"]["label"] == "Particular Conditions, 20.6 Arbitration" and dispute_route.confirmed(project).steps == ["notice", "talks", "final"]


def test_a_manager_can_enter_it_by_hand_and_others_cant(project, manager, member):
    body = {"steps": ["decision", "final"], "decider": "engineer", "final": "court"}
    assert member.patch(url(project), body, format="json").status_code == 403
    data = manager.patch(url(project), body, format="json").json()
    assert data["entered_by_hand"] and data["route"]["labels"] == ["The Engineer decides it", "Court"] and data["clause"] is None
    assert manager.patch(url(project), {"steps": []}, format="json").status_code == 400
    assert manager.patch(url(project), {"steps": ["final", "talks"]}, format="json").status_code == 400


def test_a_new_reading_only_suggests_a_change(project, user, manager, member):
    manager.patch(url(project), {"steps": ["talks"]}, format="json")
    dispute_route.suggest(project, proposal(), {"C1": Passage(QUOTE)})
    assert manager.get(url(project)).json()["status"] == "change_suggested" and dispute_route.confirmed(project).steps == ["talks"]
    assert member.post(url(project, "agree/")).status_code == 403
    assert manager.post(url(project, "agree/")).json()["route"]["steps"] == ["notice", "talks", "final"]
    dispute_route.suggest(project, proposal(), {"C1": Passage(QUOTE)})
    assert manager.get(url(project)).json()["status"] == "confirmed"  # The same reading isn't a change.


def test_it_comes_with_the_same_reading_as_the_dates(project, monkeypatch):
    from tracking import prefill

    class Provider:
        def complete(self, instructions, prompt):
            assert '"disputes"' in instructions
            return json.dumps({"dates": [], "disputes": proposal()})

    monkeypatch.setattr(prefill, "_passages", lambda project, provider: [Passage(QUOTE)])
    prefill.suggest_contract_dates(project, Provider())
    assert DisputeRoute.objects.get(project=project).suggested["steps"] == ["notice", "talks", "final"] and not ContractChunk.objects.exists()
