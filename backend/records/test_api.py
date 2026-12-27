from datetime import date

import pytest
from django.utils import timezone

from audit.models import AuditLog
from conftest import api_client
from projects.models import ProjectMembership
from projects.services import create_project
from records.models import Event, Item
from records import services


@pytest.fixture
def base(project):
    return f"/api/projects/{project.pk}"


@pytest.fixture
def event(project, user, manager_api):
    return services.create_event(user, project, title="Delay", occurred_on=date(2026, 3, 2))


@pytest.fixture
def item(project, user, manager_api):
    return services.create_manual_item(user, project, "Site note", "Body", date(2026, 3, 3))


def post_item(api, base, title="Note"):
    return api.post(f"{base}/items/", {"title": title, "occurred_on": "2026-03-03"}, format="json")


# Access: every record endpoint must refuse someone who isn't a member.
@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "events/"),
        ("post", "events/"),
        ("get", "items/"),
        ("post", "items/"),
        ("get", "brief/"),
        ("get", "calendar/?month=2026-03"),
    ],
)
def test_non_member_gets_404_everywhere(manager_api, colleague, base, method, path):
    response = getattr(api_client(colleague), method)(f"{base}/{path}", {}, format="json")
    assert response.status_code == 404


def test_other_company_cannot_open_an_event(event, base, other_project):
    assert api_client(other_project.owner).get(f"{base}/events/{event.pk}/").status_code == 404


def test_member_of_another_project_cannot_use_this_projects_event_id(event, user, colleague, company):
    other = create_project(colleague, name="Second")
    response = api_client(colleague).get(f"/api/projects/{other.pk}/events/{event.pk}/")
    assert response.status_code == 404


def test_ordinary_member_can_work_with_records(manager_api, project, colleague, base):
    ProjectMembership.objects.create(project=project, user=colleague)
    assert post_item(api_client(colleague), base).status_code == 201


def test_cannot_link_to_another_projects_event(item, base, manager_api, user):
    second = create_project(user, name="Second")
    foreign = services.create_event(user, second, title="Foreign")
    response = manager_api.post(f"{base}/items/{item.pk}/link/", {"event_id": str(foreign.pk)}, format="json")
    assert response.status_code == 400
    assert not item.event_links.exists()


def test_malformed_event_id_is_a_validation_error(item, base, manager_api):
    response = manager_api.post(f"{base}/items/{item.pk}/link/", {"event_id": "not-a-uuid"}, format="json")
    assert response.status_code == 400


def test_project_cannot_be_chosen_through_the_request(manager_api, base, project, other_project):
    response = manager_api.post(f"{base}/events/", {"title": "E", "type": "other", "project": str(other_project.pk)}, format="json")
    assert response.status_code == 201
    assert Event.objects.get(title="E").project == project


# Events
def test_event_summary_counts_items_and_next_due(manager_api, event, item, base, user):
    services.link_item(user, item, event)
    services.add_deadline(user, event, action="Notice", start_date=date(2026, 3, 2), period_days=28)
    summary = manager_api.get(f"{base}/events/").json()[0]
    assert summary["item_count"] == 1
    assert summary["next_due"] == "2026-03-30"


def test_the_trail_is_newest_first_and_holds_only_what_happened(manager_api, event, item, base, user):
    services.link_item(user, item, event)
    services.record_action(user, event, "Notice sent", "", date(2026, 3, 5))
    services.add_deadline(user, event, action="Claim", start_date=date(2026, 3, 2), period_days=28)
    timeline = manager_api.get(f"{base}/events/{event.pk}/").json()["timeline"]
    assert [entry["kind"] for entry in timeline] == ["action", "manual"]  # The due date is in What's next.


def test_event_can_be_closed(manager_api, event, base):
    response = manager_api.patch(f"{base}/events/{event.pk}/", {"status": "closed"}, format="json")
    assert response.json()["status"] == "closed"


def test_invalid_event_is_refused(manager_api, base):
    assert manager_api.post(f"{base}/events/", {"title": ""}, format="json").status_code == 400


# Inbox tabs
def test_item_moves_between_tabs(manager_api, event, item, base):
    def tab():
        return manager_api.get(f"{base}/items/").json()[0]["tab"]

    assert tab() == "action"
    manager_api.post(f"{base}/items/{item.pk}/link/", {"event_id": str(event.pk)}, format="json")
    assert tab() == "filed"
    manager_api.post(f"{base}/items/{item.pk}/not-relevant/")
    assert tab() == "not_relevant"
    manager_api.post(f"{base}/items/{item.pk}/unlink/")
    assert tab() == "not_relevant"


def test_unlinking_returns_item_to_action_required(manager_api, event, item, base):
    manager_api.post(f"{base}/items/{item.pk}/link/", {"event_id": str(event.pk)}, format="json")
    response = manager_api.post(f"{base}/items/{item.pk}/unlink/")
    assert response.json()["tab"] == "action"


def test_action_items_stay_out_of_the_inbox(manager_api, event, base, user):
    services.record_action(user, event, "Notice sent", "", date(2026, 3, 5))
    assert manager_api.get(f"{base}/items/").json() == []


def test_script_in_a_title_is_stored_as_plain_text(manager_api, base):
    title = "<script>alert(1)</script>"
    response = post_item(manager_api, base, title)
    assert response.json()["title"] == title
    assert response["Content-Type"] == "application/json"


# Deadlines
def test_due_date_from_the_request_is_ignored(manager_api, event, base):
    response = manager_api.post(
        f"{base}/events/{event.pk}/deadlines/",
        {"action": "Notice", "start_date": "2026-03-02", "period_days": 28, "due_date": "2030-01-01"},
        format="json",
    )
    assert response.json()["due_date"] == "2026-03-30"


def test_deadline_can_be_marked_done(manager_api, event, base, user):
    deadline = services.add_deadline(user, event, action="N", start_date=date(2026, 3, 2), period_days=1)
    response = manager_api.patch(f"{base}/deadlines/{deadline.pk}/", {"status": "done"}, format="json")
    assert response.json()["status"] == "done"


def test_not_applicable_without_reason_is_refused(manager_api, event, base, user):
    deadline = services.add_deadline(user, event, action="N", start_date=date(2026, 3, 2), period_days=1)
    response = manager_api.patch(f"{base}/deadlines/{deadline.pk}/", {"status": "not_applicable"}, format="json")
    assert response.status_code == 400


# Brief and calendar
def test_brief_counts_todays_items_and_due_dates(manager_api, event, base, user):
    today = timezone.now().date()
    services.create_manual_item(user, event.project, "Today", "", today)
    services.add_deadline(user, event, action="Soon", start_date=today, period_days=3)
    services.add_deadline(user, event, action="Later", start_date=today, period_days=30)
    assert manager_api.get(f"{base}/brief/").json() == {"new_today": 1, "decisions_needed": 1, "due_soon": 1}


def test_calendar_groups_activity_by_date(manager_api, event, item, base, user):
    services.add_deadline(user, event, action="Notice", start_date=date(2026, 3, 1), period_days=2)
    days = manager_api.get(f"{base}/calendar/?month=2026-03").json()
    assert days["2026-03-02"]["entries"][0]["kind"] == "event"
    assert days["2026-03-03"]["entries"][0] == {
        "id": str(event.deadlines.get().pk), "kind": "due", "label": "Due: Notice", "event_id": str(event.pk),
    }
    assert days["2026-03-03"]["items"][0]["title"] == "Site note"


def test_calendar_excludes_other_months(manager_api, event, base):
    assert manager_api.get(f"{base}/calendar/?month=2026-04").json() == {}


@pytest.mark.parametrize("month", ["", "2026-13", "nonsense", "2026-3"])
def test_calendar_rejects_invalid_months(manager_api, base, month):
    assert manager_api.get(f"{base}/calendar/?month={month}").status_code == 400


def test_audit_entries_name_the_acting_user(manager_api, base, user):
    post_item(manager_api, base)
    assert AuditLog.objects.get(action="item.created").actor_user == user
    assert Item.objects.get().created_by == user
