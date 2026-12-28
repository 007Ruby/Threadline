"""Each finished example goes through every step of its workflow, in order, and ends with its money asked for."""
import pytest

from core import practice_workflows as examples
from core.test_practice_clinic import both, clinic  # noqa: F401
from records.models import Event
from tracking import contract_changes, whats_next
from tracking.models import Milestone, SentRecord

pytestmark = pytest.mark.django_db

SENT = {
    examples.VARIATION: ["notice", "price", "price"],
    examples.REFUSED: ["price", "notice", "claim"],
    examples.CLAIM: ["notice", "claim", "interim_claim", "interim_claim", "final_claim"],
    examples.DISPUTE: ["notice", "claim"],
    examples.NO_COST: [],
}
REACHED = {
    examples.VARIATION: ["proposal_asked", "proposal_changes", "variation_ordered", "variation_agreed"],
    examples.REFUSED: ["variation_refused", "effects_ended", "claim_rejected"],
    examples.CLAIM: ["effects_ended", "claim_agreed"],
    examples.DISPUTE: ["effects_ended", "claim_rejected", "in_dispute"],
    examples.NO_COST: ["effects_ended"],
}


def test_each_example_goes_through_its_whole_workflow(clinic):  # noqa: F811
    for title in examples.WORKFLOWS:
        event = Event.objects.get(project=clinic, title=title)
        assert list(SentRecord.objects.filter(event=event).order_by("sent_on").values_list("kind", flat=True)) == SENT[title], title
        reached = list(Milestone.objects.filter(event=event, undone_at=None).order_by("on_date", "created_at").values_list("kind", flat=True))
        assert [kind for kind in reached if kind in REACHED[title]] == REACHED[title], (title, reached)
        assert event.status == "closed" and whats_next.for_event(event, clinic.owner)["items"] == [], title


def test_what_was_agreed_is_on_the_contract_page_and_in_an_ipa(clinic):  # noqa: F811
    rows = {row["title"]: (row["amount"], row["days"]) for row in contract_changes.work(clinic)}
    assert rows[examples.VARIATION] == (48000, 4) and rows[examples.CLAIM] == (80000, 18)
    assert rows[examples.DISPUTE] == (90000, 8) and rows[examples.REFUSED] == (20000, None)
    assert Event.objects.get(title=examples.VARIATION).variation.asked_for_in is not None
    for title in (examples.REFUSED, examples.CLAIM, examples.DISPUTE):
        assert Event.objects.get(title=title).issues.get().asked_for_in is not None, title
