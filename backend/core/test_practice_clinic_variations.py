"""A variation at each step, and emails still to sort."""
import pytest

from core.test_practice_clinic import both, clinic  # noqa: F401
from records.models import Item
from tracking import variations
from tracking.models import Variation
from tracking.whats_next import for_event

pytestmark = pytest.mark.django_db


def test_there_is_a_variation_at_every_step(clinic):  # noqa: F811
    found = Variation.objects.filter(project=clinic)
    assert {variations.stage(v) for v in found} == {"accepted", "verbal", "price", "answer", "decide", "statement", "finish", "closed"}
    steps = [step for v in found for step in for_event(v.event, clinic.owner)["items"]]
    assert {step["progress"]["state"] for step in steps if step.get("progress")} >= {"draft", "published"}
    assert found.filter(event__binned_at__isnull=False).count() == 1 and any(step.get("reminded") for step in steps)


def test_everything_the_engineer_can_say_is_there(clinic):  # noqa: F811
    found = Variation.objects.filter(project=clinic)
    assert {v.answer for v in found} == {"", *Variation.Answer.values}
    assert any(variations.discussed(v) for v in found) and Item.objects.filter(project=clinic, title="What the Engineer said").exists()
    assert {"Not accepted as a variation, and claimed", "Not going ahead, nothing to claim"} <= {variations.status(v) for v in found}


def test_the_unsorted_emails_wait_in_the_inbox(clinic):  # noqa: F811
    assert Item.objects.get(project=clinic, title__startswith="Site Instruction SI-12").suggestions.get().payload["type"] == "variation"
    assert Item.objects.filter(project=clinic, project_unsure=True).count() == 1
