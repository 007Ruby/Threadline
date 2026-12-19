from datetime import date

import pytest

from audit.models import AuditLog
from records import services
from records.models import Deadline, Event, Item
from records.selectors import build_timeline, calendar_month, events_with_summary, inbox_items, morning_brief

pytestmark = pytest.mark.django_db


@pytest.fixture
def events(project, user):
    return [services.create_event(user, project, title=title) for title in ["Groundwater", "EI-044"]]


def note(project, user, title):
    return services.create_manual_item(user, project, title, "", date(2026, 12, 10))


def test_a_binned_event_leaves_every_view_but_keeps_its_records(project, user, events):
    only_here, shared = note(project, user, "Pump log"), note(project, user, "Minutes")
    services.link_item(user, only_here, events[0])
    services.file_item(user, shared, events)
    services.add_deadline(user, events[0], action="Detailed claim", start_date=date(2026, 12, 10), period_days=3)
    services.bin_event(user, events[0])

    assert [e.title for e in events_with_summary(project, user)] == ["EI-044"]
    # Filed only under the binned event: it sits in the Bin with the event. Filed elsewhere too: it stays.
    assert [i.title for i in inbox_items(project, user)] == ["Minutes"]
    assert inbox_items(project, user).get(title="Minutes").active_event_title == "EI-044"
    assert morning_brief(project, date(2026, 12, 10), user)["due_soon"] == 0
    assert all(e["kind"] != "due" for day in calendar_month(project, 2026, 12, user).values() for e in day["entries"])
    assert build_timeline(events[1], user)[0]["also_in"] == []
    # Nothing was unlinked or deleted.
    assert {e["title"] for e in build_timeline(events[0], user) if e["kind"] != "deadline"} == {"Pump log", "Minutes"}
    assert Deadline.objects.filter(event=events[0]).count() == 1


def test_restoring_an_event_brings_everything_back(project, user, events):
    pump = note(project, user, "Pump log")
    services.link_item(user, pump, events[0])
    services.bin_event(user, events[0])
    services.restore_event(user, events[0])
    assert {e.title for e in events_with_summary(project, user)} == {"Groundwater", "EI-044"}
    assert inbox_items(project, user).get(title="Pump log").active_event_title == "Groundwater"
    actions = list(AuditLog.objects.filter(action__in=["event.binned", "event.restored"]).values_list("action", flat=True))
    assert sorted(actions) == ["event.binned", "event.restored"]


def test_only_unfiled_items_go_to_the_bin(project, user, events):
    loose, filed = note(project, user, "Parking pass"), note(project, user, "Pump log")
    services.link_item(user, filed, events[0])
    with pytest.raises(services.StillFiled):
        services.bin_item(user, filed)
    services.bin_item(user, loose)
    assert [i.title for i in inbox_items(project, user)] == ["Pump log"]
    services.restore_item(user, loose)
    assert inbox_items(project, user).filter(title="Parking pass").exists()


def test_binned_events_cannot_be_suggested_or_chosen(project, user, events):
    from records.triage import _event_list

    services.bin_event(user, events[0])
    item = note(project, user, "Letter")
    keyed, listing = _event_list(project, user)
    assert "Groundwater" not in listing and len(keyed) == 1
    assert Item.objects.get(pk=item.pk).binned_at is None
    assert Event.objects.get(pk=events[0].pk).binned_by == user
