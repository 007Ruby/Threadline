"""Between them, the two practice projects have a record at every step the app can show."""
import re
from pathlib import Path

import pytest

from core.test_practice_clinic import both, clinic  # noqa: F401
from records.models import Event
from tracking import dispute_next, disputes, whats_next
from tracking.models import Issue, Payment, Variation
from tracking.variation_next import for_variation

pytestmark = pytest.mark.django_db
TYPES = Path(__file__).resolve().parents[2] / "frontend" / "src" / "api" / "types.ts"


def kinds_in_the_app():
    """Every kind of step the app can draw, read from its own list."""
    found = re.findall(r'interface (?:Next|Payment|Variation)Step.*?\n  kind: ([^;]+);', TYPES.read_text(), re.S)
    assert len(found) == 3
    return {kind for union in found for kind in re.findall(r'"(\w+)"', union)}


def shown(project):
    for event in Event.objects.filter(project=project, binned_at=None):
        yield from whats_next.for_event(event, project.owner)["items"]
    for variation in Variation.objects.filter(project=project):
        yield from for_variation(variation, project.owner)["items"]
    for payment in Payment.objects.filter(project=project):
        yield from whats_next.for_payment(payment, project.owner)["items"]


def test_every_kind_of_step_is_there_to_try(both):  # noqa: F811
    assert {step["kind"] for project in both for step in shown(project)} == kinds_in_the_app()


def test_every_point_of_a_dispute_is_there(clinic):  # noqa: F811
    found = {disputes.stage(issue) for issue in Issue.objects.filter(project=clinic, kind="notice", outcome="")}
    assert found >= set(dispute_next.STAGES) - {"unknown"}  # The first project has one whose steps nobody accepted.
    assert any(step.get("overdue") for step in shown(clinic))


def test_every_ending_is_there(both):  # noqa: F811
    assert {issue.outcome for issue in Issue.objects.all()} == {"", *Issue.Outcome.values}
