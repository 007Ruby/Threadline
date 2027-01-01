"""Deleting a project closes it for everyone and keeps its records, so a manager can restore it."""
import pytest
from django.core.management import call_command
from django.utils import timezone

from audit.models import AuditLog
from conftest import api_client
from projects.models import MailboxConnection, Project, ProjectMembership
from projects.services import delete_project, restore_project
from records.intake import receive_email
from records.models import AISuggestion, Event, Item
from records.selectors import inbox_items

RAW = b"From: d.price@northgate.test\r\nTo: ruby@gulf.test\r\nSubject: Crane\r\nDate: Mon, 7 Dec 2026 09:00:00 +0400\r\nMessage-ID: <%s@x>\r\n\r\nThe crane is down."


@pytest.fixture
def second(user):
    project = Project.objects.create(owner=user, name="Second")
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    return project


@pytest.fixture
def mailbox(project, user):
    return MailboxConnection.objects.create(project=project, user=user, address="ruby@gulf.test", connected_at=timezone.now())


def names(client):
    return [row["name"] for row in client.get("/api/projects/").json()]


def test_deleting_closes_it_for_everyone_and_restoring_opens_it_again(manager_api, project, colleague):
    ProjectMembership.objects.create(project=project, user=colleague, role="member")
    member = api_client(colleague)
    event = Event.objects.create(project=project, title="Groundwater")
    here = f"/api/projects/{project.pk}/"
    assert manager_api.delete(here).status_code == 204
    for client in [manager_api, member]:
        assert names(client) == []
        assert client.get(here).status_code == client.get(f"{here}events/{event.pk}/").status_code == 404
    found = manager_api.get("/api/projects/deleted/").json()
    assert [(row["name"], bool(row["deleted_by"])) for row in found] == [("Marina Heights", True)]
    assert manager_api.post(f"{here}restore/").status_code == 200
    assert names(member) == ["Marina Heights"]
    assert member.get(f"{here}events/{event.pk}/").status_code == 200
    assert manager_api.get("/api/projects/deleted/").json() == []
    assert set(AuditLog.objects.filter(entity_id=str(project.pk)).values_list("action", flat=True)) == {"project.deleted", "project.restored"}


def test_only_a_manager_can_delete_or_restore(project, user, colleague, other_project):
    ProjectMembership.objects.create(project=project, user=colleague, role="member")
    member, stranger = api_client(colleague), api_client(other_project.owner)
    here = f"/api/projects/{project.pk}/"
    assert member.delete(here).status_code == 403
    assert stranger.delete(here).status_code == 404
    delete_project(user, project)
    assert member.get("/api/projects/deleted/").json() == stranger.get("/api/projects/deleted/").json() == []
    assert member.post(f"{here}restore/").status_code == 403
    assert stranger.post(f"{here}restore/").status_code == 404


def test_a_company_administrator_can_restore_but_not_twice(project, user, colleague):
    colleague.role = "admin"
    colleague.save()
    delete_project(user, project)
    admin = api_client(colleague)
    assert [row["name"] for row in admin.get("/api/projects/deleted/").json()] == ["Marina Heights"]
    assert admin.post(f"/api/projects/{project.pk}/restore/").status_code == 200
    assert admin.post(f"/api/projects/{project.pk}/restore/").status_code == 404


def test_emails_waiting_for_a_project_wait_in_another_one(manager_api, project, second, user, mailbox):
    item, _ = receive_email(mailbox, RAW % b"1")
    Item.objects.filter(pk=item.pk).update(project=project, project_unsure=True)
    delete_project(user, project)
    item.refresh_from_db()
    assert item.project == second and item.project_unsure
    assert item in inbox_items(second, user)


def test_new_emails_go_to_the_projects_that_are_left(manager_api, project, second, user, mailbox):
    # The mailbox is kept on the deleted project's row, and still works for the others.
    delete_project(user, project)
    item, created = receive_email(mailbox, RAW % b"2")
    assert created and item.project == second and not item.project_unsure


def test_with_no_other_project_an_email_is_kept_unread_by_the_ai(manager_api, project, user, mailbox, monkeypatch):
    monkeypatch.setattr("records.intake._suggest", lambda item: pytest.fail("The AI read an email for a deleted project."))
    delete_project(user, project)
    item, _ = receive_email(mailbox, RAW % b"3")
    assert item.project == project and not AISuggestion.objects.exists()
    restore_project(user, project)
    assert item in inbox_items(project, user)


def test_its_not_relevant_emails_leave_the_shared_list(manager_api, project, second, user, mailbox):
    item, _ = receive_email(mailbox, RAW % b"4")
    Item.objects.filter(pk=item.pk).update(project=project, not_relevant=True, project_unsure=False)
    assert item in inbox_items(second, user)
    delete_project(user, project)
    assert item not in inbox_items(second, user)


def test_the_daily_check_skips_it(project, second, user, monkeypatch):
    checked = []
    monkeypatch.setattr("tracking.management.commands.daily_check.run_checks", checked.append)
    delete_project(user, project)
    call_command("daily_check")
    assert checked == [second]
