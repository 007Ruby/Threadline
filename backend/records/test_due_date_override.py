from datetime import date

import pytest

from audit.models import AuditLog
from records import services


def url(project, deadline):
    return f"/api/projects/{project.pk}/deadlines/{deadline.pk}/"


@pytest.fixture
def deadline(project, user, manager_api):
    event = services.create_event(user, project, title="Late drawings")
    return services.add_deadline(user, event, action="Submit claim", start_date=date(2026, 11, 3), period_days=42)


def test_a_hand_set_date_replaces_the_calculated_one_but_keeps_it(manager_api, project, deadline):
    body = manager_api.patch(url(project, deadline), {"due_date_override": "2026-12-20", "override_reason": "Engineer agreed an extension"}, format="json").json()
    assert body["due_date"] == "2026-12-20" and body["calculated_due_date"] == "2026-12-15"
    assert body["override_reason"] == "Engineer agreed an extension"
    deadline.refresh_from_db()
    assert AuditLog.objects.filter(action="deadline.updated", entity_id=str(deadline.pk)).exists()


def test_resetting_goes_back_to_the_calculated_date(manager_api, project, deadline):
    manager_api.patch(url(project, deadline), {"due_date_override": "2026-12-20", "override_reason": "x"}, format="json")
    body = manager_api.patch(url(project, deadline), {"due_date_override": None}, format="json").json()
    assert body["due_date"] == "2026-12-15" and body["due_date_override"] is None and body["override_reason"] == ""


def test_changing_the_period_moves_only_the_calculated_date_while_overridden(user, deadline):
    services.update_deadline(user, deadline, due_date_override=date(2026, 12, 20))
    services.update_deadline(user, deadline, period_days=28)
    assert deadline.calculated_due_date == date(2026, 12, 1) and deadline.due_date == date(2026, 12, 20)


def test_a_not_applicable_due_date_can_be_reopened(manager_api, project, deadline):
    manager_api.patch(url(project, deadline), {"status": "not_applicable", "status_reason": "Waived"}, format="json")
    body = manager_api.patch(url(project, deadline), {"status": "open"}, format="json").json()
    assert body["status"] == "open" and body["status_reason"] == ""


def test_whats_next_and_the_source_show_both_dates(manager_api, project, deadline):
    manager_api.patch(url(project, deadline), {"due_date_override": "2026-12-20", "override_reason": "Agreed"}, format="json")
    entry = manager_api.get(f"/api/projects/{project.pk}/events/{deadline.event_id}/next/").json()["items"][0]
    assert entry["due_date"] == "2026-12-20" and entry["date_changed"] and entry["why"]["due"] == "2026-12-15"
    source = manager_api.get(f"{url(project, deadline)}source/").json()
    assert source["override"] == {"date": "2026-12-20", "reason": "Agreed"} and source["calculated_due_date"] == "2026-12-15"
