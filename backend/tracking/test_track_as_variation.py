"""An event about a change to the work can be followed as a variation, without losing anything on it."""
from datetime import date

import pytest

from assistant.context import ContextBuilder
from conftest import api_client
from core.ai import FakeProvider
from projects.models import ProjectMembership
from records import services
from records.models import Event
from tracking import issues, variations, whats_next
from tracking.models import ContractDate, Issue, Variation
from tracking.today import today_for


@pytest.fixture
def event(project, user, colleague):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    ProjectMembership.objects.create(project=project, user=colleague, role="member")
    event = services.create_event(user, project, title="EI-044 podium waterproofing", description="A new membrane.")
    shared, private = (services.create_manual_item(user, project, title, "", date(2026, 12, 14)) for title in ("EI-044", "Our worst case"))
    services.file_item(user, shared, [event])
    services.file_item(user, private, [event], private=True)
    services.add_deadline(user, event, action="Supplier's quote", start_date=date(2026, 12, 14), period_days=14)
    return event


def track(user, event):
    return api_client(user).post(f"/api/projects/{event.project_id}/events/{event.pk}/track-as-variation/")


def asked(event, user):
    return next((s for s in whats_next.for_event(event, user)["items"] if s["kind"] == "is_variation"), None)


def test_only_a_manager_is_asked_and_only_about_changes(event, user, colleague, project):
    assert asked(event, user) and asked(event, colleague) is None and track(colleague, event).status_code == 403
    assert asked(services.create_event(user, project, title="Crane breakdown"), user) is None


def test_with_nothing_sent_everything_moves(event, user, colleague):
    variation = Variation.objects.get(pk=track(user, event).json()["variation_id"])
    assert variation.reference == "EI-044" and variation.instructed_on == date(2026, 12, 14) and variation.event is None
    titles = lambda person: {row["title"] for row in api_client(person).get(f"/api/projects/{event.project_id}/variations/{variation.pk}/").json()["timeline"]}  # noqa: E731
    assert titles(user) == {"EI-044", "Our worst case"} and titles(colleague) == {"EI-044"}  # Private stays private.
    assert variation.file.deadlines.get().action == "Supplier's quote"
    assert Event.objects.get(pk=event.pk).binned_at


def test_with_a_notice_the_event_stays_and_is_linked(event, user):
    issues.start(user, event, Issue.Kind.NOTICE)
    variation = Variation.objects.get(pk=track(user, event).json()["variation_id"])
    assert variation.event == event and Event.objects.get(pk=event.pk).binned_at is None
    assert variations.claimed(variation) == event and asked(event, user) is None
    assert track(user, event).status_code == 400


def test_an_event_with_only_an_rfi_still_needs_its_notice(event, user):
    issues.start(user, event, Issue.Kind.QUESTION)
    variation = Variation.objects.get(pk=track(user, event).json()["variation_id"])
    assert variation.event == event and variations.unanswered_notice(variation)
    assert variations.claim(user, variation) == event and event.issues.filter(kind="notice").count() == 1


def test_it_is_on_today_the_calendar_and_in_the_chatbots_context(event, user, project):
    ContractDate.objects.create(project=project, rule="variation_price", state="period", period_days=14, counted_from="instructed", confirmed_by=user)
    variation = Variation.objects.get(pk=track(user, event).json()["variation_id"])
    [row] = [row for row in today_for(project, user)["items"] if "variation" in row]
    assert row["variation"] == {"id": str(variation.pk), "title": variation.title} and row["title"].endswith("send your price")
    days = api_client(user).get(f"/api/projects/{project.pk}/calendar/?month=2026-12").json()
    [entry] = [e for e in days["2026-12-28"]["entries"] if e.get("variation_id")]
    assert entry["label"] == "Due: EI-044 podium waterproofing: send your price" and entry["why"]["days"] == 14
    text = ContextBuilder(project, user, FakeProvider()).build("What does EI-044 cost?").text
    assert "EI-044: EI-044 podium waterproofing: Price not sent." in text and "price due 2026-12-28" in text
