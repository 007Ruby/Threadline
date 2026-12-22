from datetime import date

import pytest

from assistant.chat import ask
from audit.models import AuditLog
from conftest import api_client
from core.ai import FakeProvider
from projects.models import ProjectMembership
from records import services
from records.models import AISuggestion
from reports.models import AIReport


def url(project):
    return f"/api/projects/{project.pk}/reports/"


@pytest.fixture
def ai_deadline(project, user, manager_api):
    event = services.create_event(user, project, title="Late drawings")
    item = services.create_manual_item(user, project, "Notice sent", "", date(2026, 11, 3))
    services.link_item(user, item, event)
    suggestion = AISuggestion.objects.create(
        project=project, event=event, item=item, type="due_date",
        payload={"action": "Submit claim", "start_date": "2026-11-03", "period_days": 42, "day_basis": "calendar",
                 "chunk_id": None, "clause_label": "Part I, 20.1", "quote": "within 42 days"},
    )
    return services.confirm_due_date(user, suggestion)


@pytest.fixture
def staff(other_project):
    staff = other_project.owner
    staff.is_staff = True
    staff.save()
    return api_client(staff)


def send(api, project, kind, target, **extra):
    return api.post(url(project), {"kind": kind, "target_id": str(target.pk), **extra}, format="json")


def test_reports_are_saved_and_listed_for_their_author(manager_api, project, ai_deadline):
    response = send(manager_api, project, "wrong_source", ai_deadline, comment="Wrong clause")
    assert response.status_code == 201 and response.json()["escalated"] is False
    listed = manager_api.get(url(project)).json()
    assert [entry["kind_label"] for entry in listed] == ["Due date source marked wrong"]


def test_manual_due_dates_can_be_reported_but_not_as_a_wrong_ai_source(manager_api, project, user, ai_deadline):
    manual = services.add_deadline(user, ai_deadline.event, action="Mine", start_date=date(2026, 11, 3), period_days=7)
    assert send(manager_api, project, "wrong_source", manual).status_code == 400
    assert send(manager_api, project, "due_date_not_applicable", manual, escalate=True).status_code == 201


def test_dismissed_suggestions_and_own_chat_answers_can_be_reported(manager_api, project, user, ai_deadline):
    assert send(manager_api, project, "due_date_dismissed", ai_deadline.suggestion).status_code == 201
    _, reply = ask(user, project, FakeProvider(), "Notice period?")
    assert send(manager_api, project, "chat_answer", reply, escalate=True).status_code == 201


def test_someone_elses_chat_and_other_projects_records_are_refused(manager_api, project, user, colleague, ai_deadline, other_project):
    ProjectMembership.objects.create(project=project, user=colleague)
    _, reply = ask(user, project, FakeProvider(), "Notice period?")
    assert send(api_client(colleague), project, "chat_answer", reply).status_code == 404
    other_member = api_client(other_project.owner)
    assert send(other_member, other_project, "wrong_source", ai_deadline).status_code == 404


def test_each_persons_list_is_private(manager_api, project, colleague, ai_deadline):
    send(manager_api, project, "wrong_source", ai_deadline)
    ProjectMembership.objects.create(project=project, user=colleague)
    assert api_client(colleague).get(url(project)).json() == []


def test_staff_see_only_escalated_reports(manager_api, project, user, ai_deadline, staff):
    send(manager_api, project, "wrong_source", ai_deadline, comment="Kept private")
    send(manager_api, project, "due_date_dismissed", ai_deadline.suggestion, comment="Please look", escalate=True)
    listed = staff.get("/api/review/reports/").json()
    assert [entry["comment"] for entry in listed] == ["Please look"]
    assert listed[0]["company"] == user.company.name and listed[0]["reporter"] == user.username


def test_staff_open_a_report_with_its_snapshot_and_the_view_is_recorded(manager_api, project, user, ai_deadline, staff):
    send(manager_api, project, "wrong_source", ai_deadline, escalate=True)
    report_id = AIReport.objects.get().pk
    detail = staff.get(f"/api/review/reports/{report_id}/").json()
    assert detail["snapshot"]["due_date"]["clause"]["quote"] == "within 42 days"
    assert AuditLog.objects.get(action="ai_report.viewed").company == user.company


def test_staff_update_status_and_notes_and_filter_by_status(manager_api, project, ai_deadline, staff):
    send(manager_api, project, "wrong_source", ai_deadline, escalate=True)
    report_id = AIReport.objects.get().pk
    updated = staff.patch(f"/api/review/reports/{report_id}/", {"status": "fixed", "staff_note": "Prompt fixed"}, format="json").json()
    assert updated["status"] == "fixed" and updated["reviewed_by"]
    assert staff.get("/api/review/reports/?status=open").json() == []
    assert manager_api.get(url(project)).json()[0]["status_label"] == "Fixed"


def test_non_staff_and_signed_out_users_cant_review(manager_api, project, ai_deadline, client):
    send(manager_api, project, "wrong_source", ai_deadline, escalate=True)
    assert manager_api.get("/api/review/reports/").status_code == 403
    assert client.get("/api/review/reports/").status_code == 401


def test_answers_can_be_marked_helpful(manager_api, project, user):
    _, reply = ask(user, project, FakeProvider(), "Notice period?")
    rated = manager_api.post(f"/api/projects/{project.pk}/chats/messages/{reply.pk}/rating/", {"rating": 1}, format="json")
    assert rated.json() == {"rating": 1}
    assert manager_api.post(f"/api/projects/{project.pk}/chats/messages/{reply.pk}/rating/", {"rating": 5}, format="json").status_code == 400


def test_timeline_due_dates_say_whether_they_came_from_the_ai(manager_api, project, user, ai_deadline):
    services.add_deadline(user, ai_deadline.event, action="Mine", start_date=date(2026, 11, 3), period_days=7)
    timeline = manager_api.get(f"/api/projects/{project.pk}/events/{ai_deadline.event_id}/").json()["timeline"]
    origins = {entry["title"]: entry["origin"] for entry in timeline if entry["kind"] == "deadline"}
    assert origins == {"Submit claim": "ai", "Mine": "manual"}
