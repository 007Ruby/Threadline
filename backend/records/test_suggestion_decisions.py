import json
from datetime import date
from unittest.mock import patch

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from core.ai import FakeProvider
from records import services
from records.models import AISuggestion
from records.triage import suggest_placement


def url(project, suffix):
    return f"/api/projects/{project.pk}/{suffix}"


class Scripted(FakeProvider):
    def __init__(self, **fields):
        self.reply = json.dumps({"event": None, "title": None, "description": None, "reason": "Why.", **fields})

    def complete(self, instructions, input):
        return self.reply


@pytest.fixture
def event(project, user, manager_api):
    return services.create_event(user, project, title="Late drawings")


@pytest.fixture
def item(project, user):
    return services.create_manual_item(user, project, "Transmittal", "Drawings issued.", date(2026, 11, 25))


def inbox(api, project):
    return {entry["id"]: entry for entry in api.get(url(project, "items/")).json()}


def test_waiting_suggestion_is_shown_with_its_reason(manager_api, project, item, event):
    suggest_placement(item, Scripted(decision="existing_event", event="E1"))
    entry = inbox(manager_api, project)[str(item.pk)]
    assert entry["tab"] == "action"
    assert entry["suggestion"]["event_id"] == str(event.pk) and entry["suggestion"]["reason"] == "Why."


def test_filing_under_the_suggested_event_accepts_it(manager_api, project, item, event, user):
    suggestion = suggest_placement(item, Scripted(decision="existing_event", event="E1"))
    manager_api.post(url(project, f"items/{item.pk}/link/"), {"event_id": str(event.pk)}, format="json")
    suggestion.refresh_from_db()
    assert suggestion.status == "accepted" and suggestion.decided_by == user
    assert inbox(manager_api, project)[str(item.pk)]["suggestion"] is None


def test_filing_elsewhere_rejects_it(manager_api, project, item, event, user):
    other = services.create_event(user, project, title="Other")
    suggestion = suggest_placement(item, Scripted(decision="existing_event", event="E2"))
    services.link_item(user, item, other)
    suggestion.refresh_from_db()
    assert suggestion.status == "rejected"


def test_a_suggested_new_event_becomes_the_event_it_was_created_as(manager_api, project, item, user):
    suggestion = suggest_placement(item, Scripted(decision="new_event", title="Groundwater", description="Hit water."))
    response = manager_api.post(url(project, "events/"), {"title": "Groundwater at Building D", "type": "other", "suggestion_id": str(suggestion.pk)}, format="json")
    assert response.status_code == 201
    created = response.json()["id"]
    suggestion.refresh_from_db()
    assert str(suggestion.event_id) == created and suggestion.status == "pending"
    manager_api.post(url(project, f"items/{item.pk}/link/"), {"event_id": created}, format="json")
    suggestion.refresh_from_db()
    assert suggestion.status == "accepted"


def test_creating_from_a_suggestion_that_is_not_a_waiting_new_event_is_refused(manager_api, project, item, event, user):
    existing = suggest_placement(item, Scripted(decision="existing_event", event="E1"))
    response = manager_api.post(url(project, "events/"), {"title": "x", "type": "other", "suggestion_id": str(existing.pk)}, format="json")
    assert response.status_code == 400
    decided = suggest_placement(item, Scripted(decision="new_event", title="y"))
    services.mark_not_relevant(user, item)
    response = manager_api.post(url(project, "events/"), {"title": "x", "type": "other", "suggestion_id": str(decided.pk)}, format="json")
    assert response.status_code == 400


def test_ai_not_relevant_shows_its_reason_and_can_be_moved_back(manager_api, project, item, event, user):
    auto = suggest_placement(item, Scripted(decision="not_relevant"))
    entry = inbox(manager_api, project)[str(item.pk)]
    assert entry["tab"] == "not_relevant" and entry["suggestion"]["type"] == "not_relevant"
    with patch("records.api.suggest_placement") as resuggest:
        moved = manager_api.post(url(project, f"items/{item.pk}/relevant/")).json()
    assert moved["tab"] == "action"
    resuggest.assert_called_once()
    assert resuggest.call_args.kwargs == {"relevant_only": True}
    auto.refresh_from_db()
    assert auto.status == "rejected" and auto.decided_by == user


def test_marking_not_relevant_rejects_a_waiting_event_suggestion(project, item, event, user):
    suggestion = suggest_placement(item, Scripted(decision="existing_event", event="E1"))
    services.mark_not_relevant(user, item)
    suggestion.refresh_from_db()
    assert suggestion.status == "rejected"


def test_one_item_can_be_read_on_its_own(manager_api, project, item):
    assert manager_api.get(url(project, f"items/{item.pk}/")).json()["title"] == "Transmittal"


def test_the_inbox_loads_suggestions_without_a_query_per_item(manager_api, project, user, event):
    for number in range(5):
        entry = services.create_manual_item(user, project, f"Item {number}", "", date(2026, 11, 25))
        suggest_placement(entry, Scripted(decision="existing_event", event="E1"))
    with CaptureQueriesContext(connection) as queries:
        manager_api.get(url(project, "items/"))
    assert len(queries) < 15


def test_suggestion_ids_from_other_projects_are_refused(manager_api, project, other_project):
    other_item = services.create_manual_item(other_project.owner, other_project, "Other", "", date(2026, 11, 25))
    foreign = AISuggestion.objects.create(project=other_project, item=other_item, type="new_event", payload={"title": "x"})
    response = manager_api.post(url(project, "events/"), {"title": "x", "type": "other", "suggestion_id": str(foreign.pk)}, format="json")
    assert response.status_code == 400
