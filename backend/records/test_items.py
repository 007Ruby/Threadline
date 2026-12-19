from datetime import date

import pytest
from django.db import IntegrityError
from django.utils import timezone

from projects.models import MailboxConnection
from records.models import EmailDetail, Event, Item, ItemEventLink


@pytest.fixture
def item(project):
    return Item.objects.create(project=project, type="email", title="Drawing delay", occurred_at=timezone.now())


@pytest.fixture
def event(project):
    return Event.objects.create(project=project, title="Drawings delay")


@pytest.fixture
def mailbox(project, user):
    return MailboxConnection.objects.create(project=project, user=user, connected_at=timezone.now())


def test_item_inherits_company(item, company):
    assert item.company == company


def test_item_can_exist_without_an_event(item):
    assert not item.event_links.exists()


def test_same_outlook_message_cannot_be_stored_twice(project, item, mailbox):
    EmailDetail.objects.create(item=item, mailbox=mailbox, graph_message_id="m1", direction="received")
    second = Item.objects.create(project=project, type="email", title="Copy", occurred_at=timezone.now())
    with pytest.raises(IntegrityError):
        EmailDetail.objects.create(item=second, mailbox=mailbox, graph_message_id="m1", direction="received")


def test_item_can_link_to_several_events_but_once_to_each(project, item, event, user):
    ItemEventLink.objects.create(item=item, event=event, linked_by=user)
    other = Event.objects.create(project=project, title="Other")
    ItemEventLink.objects.create(item=item, event=other, linked_by=user)
    with pytest.raises(IntegrityError):
        ItemEventLink.objects.create(item=item, event=event, linked_by=user)


def test_unlinked_history_allows_a_new_link(project, item, event, user):
    ItemEventLink.objects.create(item=item, event=event, linked_by=user, unlinked_at=timezone.now())
    other = Event.objects.create(project=project, title="Other")
    ItemEventLink.objects.create(item=item, event=other, linked_by=user)
    assert item.event_links.count() == 2


def test_item_cannot_link_to_another_projects_event(item, other_project, user):
    foreign = Event.objects.create(project=other_project, title="Foreign")
    with pytest.raises(ValueError):
        ItemEventLink.objects.create(item=item, event=foreign, linked_by=user)


def test_records_typed_into_the_app_belong_to_whoever_recorded_them(user, project):
    from records import services

    manual = services.create_manual_item(user, project, "Site diary", "Rain all day.", date(2026, 12, 1))
    event = services.create_event(user, project, title="Weather")
    action = services.record_action(user, event, "Notice sent", "", date(2026, 12, 2))
    assert manual.owner == action.owner == user
