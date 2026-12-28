import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from conftest import api_client
from projects.models import ProjectMembership


def members_url(project):
    return f"/api/projects/{project.pk}/members/"


def test_someone_from_another_company_can_be_added_by_username(manager_api, project, other_project):
    outsider = other_project.owner
    response = manager_api.post(members_url(project), {"username": outsider.username.upper()}, format="json")
    assert response.status_code == 201
    names = [item["name"] for item in api_client(outsider).get("/api/projects/").json()]
    assert "Marina Heights" in names
    assert api_client(outsider).get(f"/api/projects/{project.pk}/").status_code == 200


def test_the_strict_policy_refuses_other_companies(manager_api, project, other_project, settings):
    settings.PROJECT_MEMBERS_FROM_ANY_COMPANY = False
    response = manager_api.post(members_url(project), {"username": other_project.owner.username}, format="json")
    assert response.status_code == 400


def test_unknown_and_refused_usernames_get_the_same_message(manager_api, project, other_project, settings):
    unknown = manager_api.post(members_url(project), {"username": "nobody"}, format="json").json()
    settings.PROJECT_MEMBERS_FROM_ANY_COMPANY = False
    refused = manager_api.post(members_url(project), {"username": other_project.owner.username}, format="json").json()
    assert unknown == refused


def test_disabled_accounts_cannot_be_added(manager_api, project, colleague):
    colleague.is_active = False
    colleague.save()
    assert manager_api.post(members_url(project), {"username": colleague.username}, format="json").status_code == 400


def test_a_member_from_another_company_cannot_manage_members(manager_api, project, other_project):
    ProjectMembership.objects.create(project=project, user=other_project.owner)
    response = api_client(other_project.owner).post(members_url(project), {"username": "x"}, format="json")
    assert response.status_code == 403


def test_non_members_from_other_companies_still_get_404(manager_api, project, other_project):
    assert api_client(other_project.owner).get(f"/api/projects/{project.pk}/events/").status_code == 404


def test_records_keep_the_projects_company(manager_api, project, other_project, company):
    ProjectMembership.objects.create(project=project, user=other_project.owner)
    response = api_client(other_project.owner).post(f"/api/projects/{project.pk}/events/", {"title": "E", "type": "other"}, format="json")
    assert response.status_code == 201
    from records.models import Event

    assert Event.objects.get(title="E").company == company


def test_company_user_list_is_gone(manager_api):
    assert manager_api.get("/api/company-users/").status_code == 404


def test_member_list_shows_usernames(manager_api, project, user):
    assert manager_api.get(members_url(project)).json()[0]["username"] == user.username


@pytest.mark.django_db
def test_project_list_uses_a_fixed_number_of_queries(manager_api):
    with CaptureQueriesContext(connection) as queries:
        manager_api.get("/api/projects/")
    assert len(queries) < 20
