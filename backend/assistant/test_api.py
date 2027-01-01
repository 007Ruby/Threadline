from audit.models import AuditLog
from conftest import api_client
from projects.models import ProjectMembership


def base(project):
    return f"/api/projects/{project.pk}/notes/"


def add(api, project, note_type="preference", text="Be brief"):
    return api.post(base(project), {"note_type": note_type, "text": text}, format="json")


def test_non_member_cannot_read_notes(manager_api, project, colleague):
    assert api_client(colleague).get(base(project)).status_code == 404


def test_preferences_are_private_and_statements_are_shared(manager_api, project, colleague):
    ProjectMembership.objects.create(project=project, user=colleague)
    add(manager_api, project)
    add(manager_api, project, "contract_statement", "Period amended to 14 days")
    texts = [note["text"] for note in api_client(colleague).get(base(project)).json()]
    assert texts == ["Period amended to 14 days"]


def test_someone_elses_preference_cannot_be_deleted(manager_api, project, colleague):
    ProjectMembership.objects.create(project=project, user=colleague)
    note_id = add(manager_api, project).json()["id"]
    assert api_client(colleague).delete(f"{base(project)}{note_id}/").status_code == 404


def test_note_can_be_updated_and_deleted_with_audit_entries(manager_api, project):
    note_id = add(manager_api, project).json()["id"]
    assert manager_api.patch(f"{base(project)}{note_id}/", {"text": "Be formal"}, format="json").json()["text"] == "Be formal"
    assert manager_api.delete(f"{base(project)}{note_id}/").status_code == 204
    assert AuditLog.objects.filter(action="note.deleted").exists()


def test_invalid_note_type_is_refused(manager_api, project):
    assert add(manager_api, project, "other").status_code == 400


def test_a_preference_is_the_same_in_every_project_and_a_statement_stays_in_its_own(manager_api, project, user):
    second = manager_api.post("/api/projects/", {"name": "Second"}, format="json").json()["id"]
    add(manager_api, project)
    add(manager_api, project, "contract_statement", "The site opens at 7")
    there = f"/api/projects/{second}/notes/"
    notes = manager_api.get(there).json()
    assert [note["text"] for note in notes] == ["Be brief"]
    assert manager_api.delete(f"{there}{notes[0]['id']}/").status_code == 204
    assert [note["text"] for note in manager_api.get(f"/api/projects/{project.pk}/notes/").json()] == ["The site opens at 7"]
