from datetime import date

import pytest

from audit.models import AuditLog
from conftest import api_client
from projects.models import ProjectMembership
from records import services
from records.models import Deadline
from tracking import contract_dates
from tracking.models import ContractDate
from tracking.rules import RULES

URL = "/api/projects/{}/contract-dates/"
NOTICE = {"state": "period", "period_days": 28, "day_basis": "calendar", "counted_from": "aware",
          "chunk_id": None, "label": "Particular Conditions, 20.1", "quote": "within 28 days", "reason": "Clause 20.1."}


@pytest.fixture
def member_api(project, colleague):
    ProjectMembership.objects.create(project=project, user=colleague, role="member")
    return api_client(colleague)


@pytest.fixture
def suggested(project):
    return ContractDate.objects.create(project=project, rule="notice", suggested=dict(NOTICE))


def due(project, user, start=date(2026, 11, 3), **fields):
    event = services.create_event(user, project, title="Crane breakdown")
    return Deadline.objects.create(event=event, action="Give notice", start_date=start, period_days=28,
                                   confirmed_by=user, contract_rule="notice", **fields)


def test_every_rule_has_a_row(manager_api, project):
    data = manager_api.get(URL.format(project.pk)).json()
    assert len(data["dates"]) == len(RULES) and data["can_edit"] is True
    assert {row["status"] for row in data["dates"]} == {"empty"}
    assert data["dates"][0]["counted_from_label"] == "becoming aware"


def test_a_suggestion_asks_its_question(manager_api, project, suggested):
    row = manager_api.get(URL.format(project.pk)).json()["dates"][0]
    assert row["status"] == "to_check"
    assert row["suggested"]["question"] == "Your contract says notices are due within 28 days of becoming aware."


def test_anyone_can_agree_the_first_time(member_api, project, suggested, colleague):
    response = member_api.post(URL.format(project.pk) + "notice/agree/")
    assert response.status_code == 200 and response.json()["status"] == "confirmed"
    suggested.refresh_from_db()
    assert suggested.period_days == 28 and suggested.confirmed_by == colleague and suggested.suggested == {}
    assert AuditLog.objects.filter(action="contract_date.confirmed").exists()


def test_members_cannot_type_values(member_api, project):
    response = member_api.patch(URL.format(project.pk) + "notice/", {"state": "period", "period_days": 14}, format="json")
    assert response.status_code == 403 and "Ask a manager" in response.json()["detail"]


def test_members_cannot_agree_to_a_change(member_api, project, suggested, user):
    suggested.state, suggested.period_days, suggested.confirmed_by = "period", 14, user
    suggested.save()
    assert member_api.post(URL.format(project.pk) + "notice/agree/").status_code == 403


def test_a_member_asks_a_manager(member_api, project, colleague):
    row = member_api.post(URL.format(project.pk) + "notice/ask/").json()
    assert row["asked_by"] == colleague.username


def test_states_without_days(manager_api, project):
    row = manager_api.patch(URL.format(project.pk) + "notice/", {"state": "no_fixed_period"}, format="json").json()
    assert row["state"] == "no_fixed_period" and row["period_days"] is None and row["target"] is None
    row = manager_api.patch(URL.format(project.pk) + "rfi_reply/", {"state": "not_found"}, format="json").json()
    assert row["state"] == "not_found" and row["status"] == "confirmed"


def test_a_period_needs_days(manager_api, project):
    response = manager_api.patch(URL.format(project.pk) + "notice/", {"state": "period"}, format="json")
    assert response.status_code == 400


def test_preview_lists_only_open_dates_that_follow_the_rule(manager_api, project, user, suggested):
    manager_api.post(URL.format(project.pk) + "notice/agree/")
    moving = due(project, user)
    due(project, user, status=Deadline.Status.DONE)
    due(project, user, due_date_override=date(2026, 12, 25), override_reason="Agreed with the Engineer")
    preview = manager_api.patch(URL.format(project.pk) + "notice/?preview=1", {"state": "period", "period_days": 14}, format="json").json()
    assert preview["moves"] == [{
        "deadline_id": str(moving.pk), "event_id": str(moving.event_id), "event_title": "Crane breakdown",
        "action": "Give notice", "from": "2026-12-01", "to": "2026-11-17",
    }]
    moving.refresh_from_db()
    assert moving.due_date == date(2026, 12, 1)  # A preview saves nothing.


def test_a_confirmed_change_moves_due_dates(manager_api, project, user, suggested):
    manager_api.post(URL.format(project.pk) + "notice/agree/")
    moving = due(project, user)
    manager_api.patch(URL.format(project.pk) + "notice/", {"state": "period", "period_days": 14}, format="json")
    moving.refresh_from_db()
    assert moving.due_date == date(2026, 11, 17)
    assert AuditLog.objects.filter(action="deadline.moved_by_contract_date").count() == 1


def test_changing_a_due_date_by_hand_stops_it_following(manager_api, project, user, suggested):
    manager_api.post(URL.format(project.pk) + "notice/agree/")
    deadline = due(project, user)
    services.update_deadline(user, deadline, period_days=21)
    manager_api.patch(URL.format(project.pk) + "notice/", {"state": "period", "period_days": 14}, format="json")
    deadline.refresh_from_db()
    assert deadline.period_days == 21 and deadline.contract_rule == ""


def test_changing_the_start_date_keeps_following(user, project):
    deadline = due(project, user)
    services.update_deadline(user, deadline, start_date=date(2026, 11, 10))
    deadline.refresh_from_db()
    assert deadline.due_date == date(2026, 12, 8) and deadline.contract_rule == "notice"


def test_unknown_rule(manager_api, project):
    assert manager_api.post(URL.format(project.pk) + "lunch/agree/").status_code == 400


def test_outsiders_see_nothing(project, other_project):
    outsider = api_client(other_project.owner)
    assert outsider.get(URL.format(project.pk)).status_code == 404


def test_a_typed_period_belongs_to_whoever_typed_it(manager_api, project, user):
    manager_api.patch(URL.format(project.pk) + "notice/", {"state": "period", "period_days": 14}, format="json")
    typed = ContractDate.objects.get(project=project, rule="notice")
    assert typed.entered_by == (user.display_name or user.username) and typed.clause is None


def test_a_period_typed_over_the_contracts_keeps_the_clause_to_compare(manager_api, project, suggested):
    for accepted_first in (False, True):
        if accepted_first:
            manager_api.post(URL.format(project.pk) + "notice/agree/")
        row = manager_api.patch(URL.format(project.pk) + "notice/", {"state": "period", "period_days": 14}, format="json").json()
        assert row["entered_by_hand"] and row["period_days"] == 14 and row["clause"]["quote"] == "within 28 days"


def test_typing_what_the_contract_says_counts_as_accepting_it(manager_api, project, suggested):
    values = {"state": "period", "period_days": 28, "day_basis": "calendar", "counted_from": "aware"}
    row = manager_api.patch(URL.format(project.pk) + "notice/", values, format="json").json()
    assert not row["entered_by_hand"] and row["clause"]["quote"] == "within 28 days"


SILENT = {"state": "no_fixed_period", "period_days": None, "day_basis": "calendar", "counted_from": "rfi_sent",
          "chunk_id": None, "label": "3.3", "quote": "within a reasonable time", "reason": "No number of days."}


def test_a_number_where_the_contract_is_silent_is_a_target_not_a_deadline(manager_api, project, user):
    date_row = ContractDate.objects.create(project=project, rule="rfi_reply", suggested=dict(SILENT))
    row = manager_api.patch(URL.format(project.pk) + "rfi_reply/", {"state": "no_fixed_period", "period_days": 14}, format="json").json()
    assert row["target"] == {"days": 14, "basis": "calendar", "by": user.display_name or user.username}
    assert row["clause"]["quote"] == "within a reasonable time" and row["status"] == "confirmed"
    date_row.refresh_from_db()
    assert date_row.usable_period is None and contract_dates.for_due_date(project, "rfi_reply") is None
    assert contract_dates.target_for(project, "rfi_reply", date(2026, 12, 3))["on"] == date(2026, 12, 17)


def test_a_target_outlives_a_new_reading(manager_api, project):
    row = ContractDate.objects.create(project=project, rule="rfi_reply", suggested=dict(SILENT))
    manager_api.patch(URL.format(project.pk) + "rfi_reply/", {"state": "not_found", "period_days": 14}, format="json")
    manager_api.post(URL.format(project.pk) + "rfi_reply/agree/")
    row.refresh_from_db()
    assert row.state == "no_fixed_period" and row.target == (14, "calendar") and row.suggested == {}


def test_no_target_before_suspending_or_terminating(manager_api, project):
    row = manager_api.patch(URL.format(project.pk) + "termination_notice/", {"state": "not_found", "period_days": 5}, format="json").json()
    assert row["target"] is None and row["can_target"] is False
