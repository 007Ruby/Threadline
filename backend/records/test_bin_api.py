from datetime import date

import pytest

from conftest import api_client
from projects.models import ProjectMembership
from records import services

pytestmark = pytest.mark.django_db


@pytest.fixture
def member_api(project, colleague):
    """A project member who isn't a manager."""
    ProjectMembership.objects.create(project=project, user=colleague, role="member")
    return api_client(colleague)


@pytest.fixture
def base(project):
    return f"/api/projects/{project.pk}"


@pytest.fixture
def event(project, user):
    return services.create_event(user, project, title="Groundwater")


@pytest.fixture
def loose(project, user):
    return services.create_manual_item(user, project, "Parking pass", "", date(2026, 12, 10))


def test_a_manager_bins_and_restores_an_event(manager_api, base, event):
    assert manager_api.delete(f"{base}/events/{event.pk}/").status_code == 204
    assert manager_api.get(f"{base}/events/").json() == []
    # It can still be opened from the Bin, but nothing can be added until it's restored.
    detail = manager_api.get(f"{base}/events/{event.pk}/").json()
    assert detail["binned_at"] is not None
    assert manager_api.post(f"{base}/events/{event.pk}/actions/", {"title": "x", "occurred_on": "2026-12-10"}).status_code == 404
    bin_ = manager_api.get(f"{base}/bin/").json()
    assert bin_["can_restore"] and [e["title"] for e in bin_["events"]] == ["Groundwater"]
    assert manager_api.post(f"{base}/events/{event.pk}/restore/").json()["binned_at"] is None
    assert len(manager_api.get(f"{base}/events/").json()) == 1


def test_a_manager_bins_an_unfiled_item_but_not_a_filed_one(manager_api, base, project, user, event, loose):
    filed = services.create_manual_item(user, project, "Pump log", "", date(2026, 12, 10))
    services.link_item(user, filed, event)
    response = manager_api.delete(f"{base}/items/{filed.pk}/")
    assert response.status_code == 400 and "Remove it from its events first" in response.json()["detail"]
    assert manager_api.delete(f"{base}/items/{loose.pk}/").status_code == 204
    assert [i["title"] for i in manager_api.get(f"{base}/items/").json()] == ["Pump log"]
    assert [i["title"] for i in manager_api.get(f"{base}/bin/").json()["items"]] == ["Parking pass"]
    assert manager_api.post(f"{base}/items/{loose.pk}/restore/").json()["tab"] == "action"


def test_members_who_are_not_managers_cannot_bin_or_restore_events(manager_api, member_api, base, project, event, loose):
    assert member_api.delete(f"{base}/events/{event.pk}/").status_code == 403
    # An unfiled item is private to its owner, so a colleague can't even find it to bin it.
    assert member_api.delete(f"{base}/items/{loose.pk}/").status_code == 404
    manager_api.delete(f"{base}/events/{event.pk}/")
    assert member_api.post(f"{base}/events/{event.pk}/restore/").status_code == 403
    assert member_api.get(f"{base}/bin/").json()["can_restore"] is False


def test_other_projects_cannot_reach_the_bin(manager_api, other_project):
    assert manager_api.get(f"/api/projects/{other_project.pk}/bin/").status_code == 404


def test_a_binned_event_cannot_be_chosen_for_filing(manager_api, base, event, loose):
    manager_api.delete(f"{base}/events/{event.pk}/")
    response = manager_api.post(f"{base}/items/{loose.pk}/link/", {"event_ids": [str(event.pk)]}, format="json")
    assert response.status_code == 400
