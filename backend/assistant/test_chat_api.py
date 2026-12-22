from datetime import date
from unittest.mock import patch

import pytest
from django.core.cache import cache

from conftest import api_client
from core.ai import AIServiceError, FakeProvider
from projects.models import ProjectMembership
from records import services


def url(project, suffix=""):
    return f"/api/projects/{project.pk}/{suffix}"


@pytest.fixture
def event(project, user, manager_api):
    event = services.create_event(user, project, title="Late drawings")
    item = services.create_manual_item(user, project, "RFI-023", "Outstanding", date(2026, 10, 1))
    services.link_item(user, item, event)
    return event


def ask(api, project, **body):
    return api.post(url(project, "chats/"), {"message": "What is late?", **body}, format="json")


def test_non_members_get_404(manager_api, project, colleague):
    assert ask(api_client(colleague), project).status_code == 404


def test_ask_returns_the_answer_and_thread(manager_api, project, event):
    response = ask(manager_api, project)
    assert response.status_code == 201
    body = response.json()
    assert body["message"]["content"] == "Fake answer." and set(body) == {"thread_id", "message"}
    thread = manager_api.get(url(project, f"chats/{body['thread_id']}/")).json()
    assert [m["role"] for m in thread["messages"]] == ["user", "assistant"]


def test_item_citations_link_to_their_event(manager_api, project, event):
    with patch.object(FakeProvider, "complete", return_value="See [I1]."):
        body = ask(manager_api, project, event_ids=[str(event.pk)]).json()
    citation = body["message"]["citations"][0]
    assert citation["kind"] == "item" and citation["event_id"] == str(event.pk)


def test_chats_are_private_to_their_author(manager_api, project, colleague, event):
    thread_id = ask(manager_api, project).json()["thread_id"]
    ProjectMembership.objects.create(project=project, user=colleague)
    other = api_client(colleague)
    assert other.get(url(project, "chats/")).json() == []
    assert other.get(url(project, f"chats/{thread_id}/")).status_code == 404
    assert ask(other, project, thread_id=thread_id).status_code == 404


def test_missing_api_key_is_explained(manager_api, project, settings):
    settings.AI_PROVIDER, settings.OPENAI_API_KEY = "openai", ""
    response = ask(manager_api, project)
    assert response.status_code == 503 and "OPENAI_API_KEY" in response.json()["detail"]


def test_ai_failure_returns_a_retry_message(manager_api, project):
    with patch.object(FakeProvider, "complete", side_effect=AIServiceError("down")):
        response = ask(manager_api, project)
    assert response.status_code == 502 and "Try again" in response.json()["detail"]


def test_invalid_requests_are_refused(manager_api, project, event):
    assert ask(manager_api, project, message="").status_code == 400
    assert ask(manager_api, project, event_ids=["not-a-uuid"]).status_code == 400


def test_asking_is_rate_limited(manager_api, project):
    cache.clear()
    from rest_framework.throttling import SimpleRateThrottle

    rates = {"user": "1000/min", "chat": "2/min"}
    with patch.object(SimpleRateThrottle, "THROTTLE_RATES", rates):
        statuses = [ask(manager_api, project).status_code for _ in range(3)]
        reading = manager_api.get(url(project, "chats/")).status_code
    cache.clear()
    assert statuses == [201, 201, 429] and reading == 200


def test_clause_citations_carry_their_clause(manager_api, project, user):
    from pathlib import Path

    from contracts.services import ingest_contract

    fixture = Path(__file__).resolve().parent.parent / "contracts" / "fixtures" / "sama_buildco_contract.pdf"
    ingest_contract(user, project, fixture.read_bytes(), "Contract")
    with patch.object(FakeProvider, "complete", return_value="See [C1]."):
        body = ask(manager_api, project, message="What does 20.1 say about notice?").json()
    citation = body["message"]["citations"][0]
    assert citation["kind"] == "clause" and citation["chunk_id"]
