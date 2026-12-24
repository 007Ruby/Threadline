"""The second look: citations must support their sentence, advice leaves the document, one closing particulars line."""
import pytest

from drafting.conftest import Script
from drafting.instructions import CLAIM
from drafting.models import Draft
from drafting.writer import RULES, write_version

pytestmark = pytest.mark.django_db

DRAFT = {
    "title": "Claim: TC-1",
    "sections": [{"heading": "Facts", "sentences": [
        {"text": "The slewing gearbox failed on 9 December.", "facts": ["N1"]},
        {"text": "The Contractor claims no profit.", "facts": ["N1"]},
        {"text": "Calculate this head by applying the combined rate.", "facts": []},
        {"text": "The standby cost is to be provided.", "facts": []},
        {"text": "Two crews stood by for three days.", "facts": ["N2"]},
        {"text": "Further particulars will be provided in due course.", "facts": []},
    ]}],
    "facts": [
        {"key": "N1", "statement": "Gearbox failed", "source": "R1", "quote": "slewing gearbox failed on 9 December"},
        {"key": "N2", "statement": "Standby", "source": "R2", "quote": "Two lifting crews were on standby for 3 days"},
    ],
    "advice": ["Attach the crane's service log."],
}
CHECK = {
    "unsupported": [{"sentence": "S2", "fact": "F1"}],
    "for_author": [{"sentence": "S3", "advice": "Work out the standby head from the combined crew rate."}],
}


def write(site, user, script, *replies):
    script.provider = Script(*replies)
    draft = Draft.objects.create(project=site.event.project, kind="claim", event=site.event, author=user)
    write_version(str(draft.pk))
    draft.refresh_from_db()
    return draft


def texts(draft):
    return [(s["text"], s["facts"]) for sec in draft.current().content["sections"] for s in sec["sentences"]]


def test_the_document_speaks_only_to_its_recipient(site, user, script):
    draft = write(site, user, script, DRAFT, CHECK)
    assert texts(draft) == [
        ("The slewing gearbox failed on 9 December.", ["F1"]),
        ("The Contractor claims no profit.", []),  # Its citation didn't support it, so it shows as unsourced.
        ("Two crews stood by for three days.", ["F2"]),
        ("Further particulars will follow.", []),  # One closing line, at the end.
    ]
    advice = [item["text"] for item in draft.stronger["items"]]
    assert advice[:3] == [
        "Attach the crane's service log.",
        "Work out the standby head from the combined crew rate.",
        "Outstanding: The standby cost is to be provided.",
    ]
    assert draft.stronger["version"] == 1


def test_a_fact_resting_only_on_internal_records_gets_advice(site, user, script):
    draft = write(site, user, script, DRAFT, CHECK)
    internal = [item["text"] for item in draft.stronger["items"] if "internal emails or notes" in item["text"]]
    assert internal and internal[0].startswith("\u201cTwo crews stood by")


def test_the_second_look_sees_each_new_sentence_with_its_quotes(site, user, script):
    write(site, user, script, DRAFT, CHECK)
    check = script.provider.prompts[1]
    assert "[S1] The slewing gearbox failed on 9 December." in check
    assert "cites F1: Gearbox failed (\u201cslewing gearbox failed on 9 December\u201d)" in check


def test_a_redraft_only_checks_new_sentences(site, user, script):
    from drafting.services import add_comment

    draft = write(site, user, script, DRAFT, {})
    add_comment(user, draft, "Mention the mobile crane.")
    script.provider = Script(
        {"replacements": {}, "facts": [], "additions": [{"after": "S1", "sentences": [{"text": "A mobile crane was hired.", "facts": []}]}]},
        {},
    )
    write_version(str(draft.pk))
    check = script.provider.prompts[1]
    assert "A mobile crane was hired." in check and "The slewing gearbox failed" not in check


def test_the_draft_is_saved_when_the_second_look_fails(site, user, script):
    from core.ai import AIServiceError

    class Flaky(Script):
        def complete(self, instructions, input):
            if "You check a construction contract document" in instructions:
                raise AIServiceError("down")
            return super().complete(instructions, input)

    script.provider = Flaky(DRAFT)
    draft = Draft.objects.create(project=site.event.project, kind="claim", event=site.event, author=user)
    write_version(str(draft.pk))
    draft.refresh_from_db()
    assert draft.status == "ready" and texts(draft)[1] == ("The Contractor claims no profit.", ["F1"])


def test_claims_argue_each_clauses_tests_from_the_projects_own_contract():
    assert "what the contractor must show to be entitled" in CLAIM
    assert "never from memory of a standard form" in CLAIM
    assert "4.12" not in CLAIM and "FIDIC" not in CLAIM  # Nothing hard-coded to one standard form.
    assert "Write only what you would say to them" in RULES
