"""The practice project has a claim to say was rejected, and one already in dispute."""
import pytest

from core.test_practice_tracking import seeded  # noqa: F401
from tracking import disputes
from tracking.models import Issue
from tracking.whats_next import for_event

pytestmark = pytest.mark.django_db


def test_one_is_in_dispute_and_left_alone(seeded):  # noqa: F811
    issue = Issue.objects.get(project=seeded, rejection_disputed=True, event__title__contains="in dispute (practice)")
    [step] = [step for step in for_event(issue.event, seeded.owner)["items"] if step["kind"] == "in_dispute"]
    assert disputes.stage(issue) == "in_dispute" and step["waiting"] and "Al Reem Legal" in step["text"]


def test_one_was_turned_down_in_an_email(seeded):  # noqa: F811
    issue = Issue.objects.get(project=seeded, event__title__contains="claim rejected (practice)")
    assert "claim_rejected" in {step["card"]["type"] for step in for_event(issue.event, seeded.owner)["items"] if step["kind"] == "card"}
