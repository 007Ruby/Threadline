"""Answers that fail a check are counted, and a time the AI didn't answer is shown and tried again."""
from datetime import UTC, datetime, timedelta

import pytest
from django.utils import timezone

from conftest import api_client
from core.ai import AIServiceError, FakeProvider
from drafting.conftest import Script
from projects.models import ProjectMembership
from records import services
from tracking import ai_problems, whats_next
from tracking.models import AIProblem
from tracking.suggest_ai import suggest_for_event

pytestmark = pytest.mark.django_db


class Down(FakeProvider):
    def embed(self, texts):
        return [self._vector(text) for text in texts]

    def complete(self, instructions, input):
        raise AIServiceError("down")


@pytest.fixture
def event(project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    event = services.create_event(user, project, title="Gate shut", type="access_delay")
    item = services.create_manual_item(user, project, "Gate 4", "Gate 4 was shut all week and the crane could not get in.", timezone.localdate())
    services.file_item(user, item, [event])
    AIProblem.objects.all().delete()
    return event


def kinds(event, user):
    return [step["kind"] for step in whats_next.for_event(event, user)["items"]]


def test_a_dropped_answer_is_counted_with_the_check_it_failed(event, user, project):
    said = [{"type": "effects_ended", "sources": [{"record": "R1", "quote": quote}]} for quote in ("Gate 4 opened again on Monday", "Gate 4")]
    assert suggest_for_event(event, Script({"suggestions": said})) == []
    assert {row["problem"] for row in ai_problems.counts(project)} == {"The quote isn't in the source", "The quote is too short to prove anything"}
    assert api_client(user).get(f"/api/projects/{project.pk}/ai-problems/").json()["days"] == 30


def test_the_event_says_when_the_ai_did_not_answer(event, user):
    suggest_for_event(event, Down())
    assert "ai_failed" in kinds(event, user)
    suggest_for_event(event, Script({"suggestions": []}))
    assert "ai_failed" not in kinds(event, user)


def test_it_tries_again_by_itself_a_few_times(event, user, project, monkeypatch, django_capture_on_commit_callbacks):
    tried = []
    monkeypatch.setattr("tracking.suggest_ai.refresh_event_suggestions", tried.append)

    def retry():
        with django_capture_on_commit_callbacks(execute=True):
            ai_problems.retry(project)

    suggest_for_event(event, Down())
    retry()
    assert tried == []  # Too soon.
    AIProblem.objects.update(updated_at=timezone.now() - timedelta(minutes=6))
    retry()
    retry()
    assert tried == [event.pk]  # Once, not on every page that's opened.
    AIProblem.objects.update(updated_at=timezone.now() - timedelta(minutes=6), tries=3)
    retry()
    assert tried == [event.pk]
    with django_capture_on_commit_callbacks(execute=True):
        assert api_client(user).post(f"/api/projects/{project.pk}/events/{event.pk}/read-again/").status_code == 202
    assert len(tried) == 2  # A person can always ask.


def test_an_email_after_midnight_in_dubai_is_that_day(event, project, user):
    item = event.item_links.get().item
    item.occurred_at = datetime(2026, 12, 3, 21, 30, tzinfo=UTC)
    assert item.day.isoformat() == "2026-12-04"
