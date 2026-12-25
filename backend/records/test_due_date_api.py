import json
from datetime import date
from unittest.mock import patch

import pytest

from conftest import api_client
from core.ai import FakeProvider
from records import services
from records.models import AISuggestion, Deadline


def url(project, suffix):
    return f"/api/projects/{project.pk}/{suffix}"


@pytest.fixture
def event(project, user, manager_api):
    return services.create_event(user, project, title="Late drawings")


@pytest.fixture
def record(project, user, event):
    item = services.create_manual_item(user, project, "Notice sent", "", date(2026, 11, 3))
    services.link_item(user, item, event)
    return item


@pytest.fixture
def suggestion(project, event, record):
    return AISuggestion.objects.create(
        project=project, event=event, item=record, type=AISuggestion.Type.DUE_DATE, reason="Notice starts it.",
        payload={"action": "Submit detailed claim", "start_date": "2026-11-03", "period_days": 42, "day_basis": "calendar",
                 "chunk_id": None, "clause_label": "Part I, 20.1", "quote": "within 42 days"},
    )


def test_event_shows_waiting_suggestions_with_their_due_date_and_sources(manager_api, project, event, record, suggestion):
    shown = manager_api.get(url(project, f"events/{event.pk}/")).json()["suggested_due_dates"]
    assert shown == [{
        "id": str(suggestion.pk), "action": "Submit detailed claim", "start_date": "2026-11-03", "period_days": 42,
        "day_basis": "calendar", "due_date": "2026-12-15", "reason": "Notice starts it.", "origin": "suggested",
        "clause": {"chunk_id": None, "label": "Part I, 20.1", "quote": "within 42 days"},
        "start_record": {"item_id": str(record.pk), "event_id": str(event.pk), "title": "Notice sent", "date": "2026-11-03"},
    }]


def test_confirming_creates_the_due_date_and_explains_it(manager_api, project, event, suggestion):
    created = manager_api.post(url(project, f"due-date-suggestions/{suggestion.pk}/confirm/"), {"period_days": 28}, format="json")
    assert created.status_code == 201 and created.json()["due_date"] == "2026-12-01"
    source = manager_api.get(url(project, f"deadlines/{created.json()['id']}/source/")).json()
    assert source["origin"] == "ai" and source["reason"] == "Notice starts it."
    assert source["clause"]["quote"] == "within 42 days" and source["start_record"]["title"] == "Notice sent"
    assert manager_api.get(url(project, f"events/{event.pk}/")).json()["suggested_due_dates"] == []


def test_dismissing_removes_the_suggestion(manager_api, project, event, suggestion):
    response = manager_api.post(url(project, f"due-date-suggestions/{suggestion.pk}/dismiss/"), {"reason": "Not needed"}, format="json")
    assert response.status_code == 204
    suggestion.refresh_from_db()
    assert suggestion.status == "rejected" and suggestion.payload["dismissed_reason"] == "Not needed"


def test_decided_or_foreign_suggestions_get_404(manager_api, project, colleague, suggestion):
    manager_api.post(url(project, f"due-date-suggestions/{suggestion.pk}/dismiss/"))
    assert manager_api.post(url(project, f"due-date-suggestions/{suggestion.pk}/confirm/")).status_code == 404
    assert api_client(colleague).post(url(project, f"due-date-suggestions/{suggestion.pk}/confirm/")).status_code == 404


def test_a_manual_due_date_explains_who_entered_it_and_its_start_record(manager_api, project, user, event, record):
    created = manager_api.post(url(project, f"events/{event.pk}/deadlines/"), {
        "action": "Reply to RFI", "start_date": "2026-11-03", "period_days": 7, "source_item_id": str(record.pk),
    }, format="json").json()
    source = manager_api.get(url(project, f"deadlines/{created['id']}/source/")).json()
    assert source["origin"] == "manual" and source["clause"] is None and source["confirmed_by"] == user.username
    assert source["start_record"]["item_id"] == str(record.pk)


def test_a_start_record_from_another_event_is_refused(manager_api, project, user, event):
    other = services.create_event(user, project, title="Other")
    elsewhere = services.create_manual_item(user, project, "Elsewhere", "", date(2026, 11, 3))
    services.link_item(user, elsewhere, other)
    response = manager_api.post(url(project, f"events/{event.pk}/deadlines/"), {
        "action": "x", "start_date": "2026-11-03", "period_days": 7, "source_item_id": str(elsewhere.pk),
    }, format="json")
    assert response.status_code == 400


def test_filing_a_record_looks_for_suggestions(manager_api, project, user, event, django_capture_on_commit_callbacks):
    item = services.create_manual_item(user, project, "Instruction", "", date(2026, 11, 3))
    with patch("tracking.suggest_ai.suggest_for_event") as suggest:
        with django_capture_on_commit_callbacks(execute=True):
            manager_api.post(url(project, f"items/{item.pk}/link/"), {"event_id": str(event.pk)}, format="json")
    assert suggest.call_args.args[0] == event


def test_recording_an_action_looks_for_suggestions(manager_api, project, event, django_capture_on_commit_callbacks):
    with patch("tracking.suggest_ai.suggest_for_event") as suggest:
        with django_capture_on_commit_callbacks(execute=True):
            manager_api.post(url(project, f"events/{event.pk}/actions/"), {"title": "Notice sent", "occurred_on": "2026-11-03"}, format="json")
    suggest.assert_called_once()


def test_a_failed_background_check_never_breaks_filing(manager_api, project, user, event, django_capture_on_commit_callbacks):
    item = services.create_manual_item(user, project, "Instruction", "", date(2026, 11, 3))
    with patch("tracking.suggest_ai.suggest_for_event", side_effect=RuntimeError("bug")):
        with django_capture_on_commit_callbacks(execute=True):
            response = manager_api.post(url(project, f"items/{item.pk}/link/"), {"event_id": str(event.pk)}, format="json")
    assert response.status_code == 200


def test_checking_now_reports_how_many_were_found(manager_api, project, event, record):
    with patch.object(FakeProvider, "complete", return_value=json.dumps({"due_dates": []})):
        assert manager_api.post(url(project, f"events/{event.pk}/suggest-due-dates/")).json() == {"found": 0}


def test_checking_now_without_a_key_explains_why(manager_api, project, event, settings):
    settings.AI_PROVIDER, settings.OPENAI_API_KEY = "openai", ""
    response = manager_api.post(url(project, f"events/{event.pk}/suggest-due-dates/"))
    assert response.status_code == 503 and "OPENAI_API_KEY" in response.json()["detail"]


def test_events_list_names_the_next_due_date(manager_api, project, user, event):
    later = services.add_deadline(user, event, action="Later", start_date=date(2026, 11, 3), period_days=42)
    sooner = services.add_deadline(user, event, action="Sooner", start_date=date(2026, 11, 3), period_days=7)
    services.update_deadline(user, later, status="open")
    summary = manager_api.get(url(project, "events/")).json()[0]
    assert summary["next_due_id"] == str(sooner.pk) and summary["next_due"] == "2026-11-10"
    services.update_deadline(user, sooner, status="done")
    assert manager_api.get(url(project, "events/")).json()[0]["next_due_id"] == str(later.pk)
    assert Deadline.objects.count() == 2
