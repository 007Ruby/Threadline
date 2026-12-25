from datetime import date

import pytest

from records import services
from records.models import AISuggestion

pytestmark = pytest.mark.django_db


@pytest.fixture
def event(user, project):
    return services.create_event(user, project, title="Access road closure")


def suggest(project, event, status=AISuggestion.Status.PENDING):
    return AISuggestion.objects.create(
        project=project, event=event, type=AISuggestion.Type.NOTICE_NEEDED, status=status, reason="Notice period.",
    )


def counts(api, project):
    return {e["title"]: e["suggestion_count"] for e in api.get(f"/api/projects/{project.pk}/events/").json()}


def test_counts_only_suggestions_waiting_for_a_decision(manager_api, project, user, event):
    services.create_event(user, project, title="Crane breakdown")
    suggest(project, event)
    suggest(project, event)
    suggest(project, event, status=AISuggestion.Status.ACCEPTED)
    suggest(project, event, status=AISuggestion.Status.REJECTED)
    AISuggestion.objects.create(project=project, event=event, type=AISuggestion.Type.EXISTING_EVENT, reason="Same.")
    assert counts(manager_api, project) == {"Access road closure": 2, "Crane breakdown": 0}


def test_the_count_does_not_inflate_other_figures(manager_api, project, user, event):
    for title in ["Letter", "Reply"]:
        item = services.create_manual_item(user, project, title, "", date(2026, 12, 1))
        services.link_item(user, item, event)
    suggest(project, event)
    suggest(project, event)
    summary = manager_api.get(f"/api/projects/{project.pk}/events/").json()[0]
    assert summary["item_count"] == 2 and summary["suggestion_count"] == 2
