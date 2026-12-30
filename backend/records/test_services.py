from datetime import date

import pytest
from rest_framework.exceptions import ValidationError

from audit.models import AuditLog
from records import services
from records.models import Event


@pytest.fixture
def event(project, user):
    return services.create_event(user, project, title="Delay")


@pytest.fixture
def item(project, user):
    return services.create_manual_item(user, project, "Site note", "Body", date(2026, 3, 2))


def test_occurred_date_is_kept_exactly(item):
    assert item.day == date(2026, 3, 2)


def test_update_event_audits_what_changed(user, event):
    services.update_event(user, event, title="New title")
    entry = AuditLog.objects.get(action="event.updated")
    assert entry.before_after == {"title": {"from": "Delay", "to": "New title"}}


def test_action_is_linked_to_its_event(user, event):
    action = services.record_action(user, event, "Notice sent", "", date(2026, 3, 2))
    assert action.event_links.get().event == event


def test_moving_an_item_keeps_history(user, project, event, item):
    other = Event.objects.create(project=project, title="Other")
    services.link_item(user, item, event)
    services.link_item(user, item, other)
    assert item.event_links.count() == 2
    assert item.event_links.get(unlinked_at__isnull=True).event == other
    assert AuditLog.objects.filter(action="item.linked").first().before_after["previous_event"] == str(event.pk)


def test_not_relevant_ends_the_active_link(user, event, item):
    services.link_item(user, item, event)
    services.mark_not_relevant(user, item)
    assert item.not_relevant and not item.event_links.filter(unlinked_at__isnull=True).exists()


def test_linking_clears_not_relevant(user, event, item):
    services.mark_not_relevant(user, item)
    assert services.link_item(user, item, event).not_relevant is False


def test_deadline_due_date_recalculates(user, event):
    deadline = services.add_deadline(user, event, action="Notice", start_date=date(2026, 3, 2), period_days=28)
    assert deadline.due_date == date(2026, 3, 30)
    services.update_deadline(user, deadline, start_date=date(2026, 3, 3))
    assert deadline.due_date == date(2026, 3, 31)


def test_not_applicable_needs_a_reason(user, event):
    deadline = services.add_deadline(user, event, action="Notice", start_date=date(2026, 3, 2), period_days=28)
    with pytest.raises(ValidationError):
        services.update_deadline(user, deadline, status="not_applicable")
    services.update_deadline(user, deadline, status="not_applicable", status_reason="Instruction withdrawn")
    assert deadline.status == "not_applicable"


def test_failed_change_leaves_no_audit_entry(user, event):
    deadline = services.add_deadline(user, event, action="Notice", start_date=date(2026, 3, 2), period_days=28)
    with pytest.raises(ValidationError):
        services.update_deadline(user, deadline, status="not_applicable")
    assert not AuditLog.objects.filter(action="deadline.updated").exists()
