"""The practice project has a claim to say was rejected, and one already in dispute under the contract's own steps."""
import pytest

from core.practice_disputes import DISPUTES
from core.test_practice_tracking import seeded  # noqa: F401
from tracking import dispute_route, disputes
from tracking.dispute_route import DisputeRoute
from tracking.models import Issue
from tracking.whats_next import for_event

pytestmark = pytest.mark.django_db


def disputed(project):
    return Issue.objects.get(project=project, rejection_disputed=True, event__title__contains="in dispute (practice)")


def test_the_steps_are_the_contracts_own_words(seeded):  # noqa: F811
    from contracts.models import ContractChunk
    from records.quotes import quote_in

    suggested = DisputeRoute.objects.get(project=seeded).suggested
    chunk = ContractChunk.objects.get(pk=suggested["chunk_id"])
    assert quote_in(chunk.text, DISPUTES) and chunk.heading.startswith("PC-20.2")
    # The same check the AI's reading goes through, on the same clause.
    clause = type("Passage", (), {"text": chunk.text, "chunk_id": chunk.pk, "part": "", "heading": ""})
    assert dispute_route.read({**suggested, "clause": "C1"}, {"C1": clause})["steps"] == ["notice", "talks", "final"]


def test_accepting_the_steps_shows_where_the_dispute_is(seeded):  # noqa: F811
    issue = disputed(seeded)
    kinds = [step["kind"] for step in for_event(issue.event, seeded.owner)["items"]]
    assert disputes.stage(issue) == "unknown" and "dispute_route" in kinds
    dispute_route.agree(seeded.owner, seeded)
    found = for_event(issue.event, seeded.owner)
    assert disputes.stage(issue) == "talks" and [step["label"] for step in found["dispute"]["steps"]] == ["Dispute raised", "Settlement talks", "Arbitration"]
