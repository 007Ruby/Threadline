"""Each event says what caused it. The type can be changed, and nothing on the event is lost when it is."""
import pytest

from audit.models import AuditLog
from records import services


@pytest.fixture
def base(project, manager_api):
    return f"/api/projects/{project.pk}/events/"


def test_an_event_keeps_its_type_and_lists_it(manager_api, base):
    made = manager_api.post(base, {"title": "Lift shaft drawings", "type": "information_delay"}, format="json").json()
    assert made["type"] == "information_delay" and made["type_label"] == "Information delay"
    assert manager_api.get(base).json()[0]["type"] == "information_delay"


def test_only_other_has_a_name_of_its_own(manager_api, base):
    made = manager_api.post(base, {"title": "Hoarding blown down", "type": "other", "type_name": "Storm damage"}, format="json").json()
    assert made["type_name"] == "Storm damage"
    changed = manager_api.patch(f"{base}{made['id']}/", {"type": "site_conditions"}, format="json").json()
    assert changed["type"] == "site_conditions" and changed["type_name"] == ""


@pytest.mark.parametrize("wrong", ["", "weather"])
def test_a_type_must_be_one_of_the_five(manager_api, base, wrong):
    assert manager_api.post(base, {"title": "Storm", "type": wrong}, format="json").status_code == 400


def test_a_change_is_kept_in_the_history(project, user):
    event = services.create_event(user, project, title="Rock at grid D4", type="site_conditions")
    services.update_event(user, event, type="other", type_name="Utilities")
    entry = AuditLog.objects.get(action="event.updated")
    assert entry.before_after["type"] == {"from": "site_conditions", "to": "other"}


def test_the_list_says_where_a_variation_is_at(manager_api, base):
    for title, kind in (("Lobby stone", "variation"), ("Crane", "other")):
        manager_api.post(base, {"title": title, "type": kind}, format="json")
    assert {row["title"]: row["where"] for row in manager_api.get(base).json()} == {"Lobby stone": "Price not sent", "Crane": ""}


def test_a_new_event_must_say_what_caused_it(manager_api, base):
    assert "type" in manager_api.post(base, {"title": "Lobby stone"}, format="json").json()
