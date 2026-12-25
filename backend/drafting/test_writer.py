"""The writer: checked facts, internal labels, rejections that stick, and redrafts that change only what they must."""

import pytest

from drafting.models import Draft
from drafting.services import add_comment, changes_since_last_version, set_rejected
from drafting.writer import write_version
from drafting.conftest import Script

pytestmark = pytest.mark.django_db

FIRST = {
    "title": "Claim: TC-1 breakdown",
    "sections": [
        {"heading": "Facts", "sentences": [
            {"text": "The slewing gearbox failed on 9 December.", "facts": ["N1"]},
            {"text": "Two crews stood by for three days.", "facts": ["N2"]},
            {"text": "The crane was struck by lightning.", "facts": ["N3"]},
        ]},
        {"heading": "Entitlement", "sentences": [{"text": "The Contractor reserves its rights.", "facts": []}]},
    ],
    "facts": [
        {"key": "N1", "statement": "Gearbox failed on 9 December", "source": "R1", "quote": "slewing gearbox failed on 9 December"},
        {"key": "N2", "statement": "Two crews on standby for 3 days", "source": "R2", "quote": "Two lifting crews were on standby for 3 days"},
        {"key": "N3", "statement": "Lightning strike", "source": "R1", "quote": "struck by lightning"},
    ],
}


def first_draft(site, user, script, reply=FIRST):
    script.provider = Script(reply)
    draft = Draft.objects.create(project=site.event.project, kind="claim", event=site.event, author=user)
    write_version(str(draft.pk))
    draft.refresh_from_db()
    return draft


def sentences(draft):
    return [(s["text"], s["facts"]) for section in draft.current().content["sections"] for s in section["sentences"]]


def test_a_first_draft_keeps_only_facts_that_quote_their_source(site, user, script):
    draft = first_draft(site, user, script)
    assert draft.status == "ready" and draft.title == "Claim: TC-1 breakdown"
    assert sorted(draft.facts.values_list("key", "statement")) == [("F1", "Gearbox failed on 9 December"), ("F2", "Two crews on standby for 3 days")]
    # The misquoted lightning fact is dropped, so its sentence stands with no facts: unsourced.
    assert sentences(draft)[2] == ("The crane was struck by lightning.", [])
    assert draft.current().number == 1


def test_internal_records_are_labelled(site, user, script):
    draft = first_draft(site, user, script)
    labels = {f.key: f.internal for f in draft.facts.all()}
    # CraneServ is outside the company; Hamad's email went only between BuildCo people.
    assert labels == {"F1": False, "F2": True}


def test_when_the_company_has_no_domains_every_record_counts_as_internal(site, user, script):
    site.event.project.company.email_domains = []
    site.event.project.company.save()
    site.box.address = "ruby@gmail.com"  # A public address suggests no company domain.
    site.box.save()
    draft = first_draft(site, user, script)
    assert set(draft.facts.values_list("internal", flat=True)) == {True}


def test_rejecting_or_commenting_enables_a_redraft_and_undoing_disables_it(site, user, script):
    draft = first_draft(site, user, script)
    fact = draft.facts.get(key="F2")
    assert not changes_since_last_version(draft)
    set_rejected(user, fact, True)
    assert changes_since_last_version(draft)
    set_rejected(user, fact, False)
    assert not changes_since_last_version(draft)
    comment = add_comment(user, draft, "Mention the standby cost.")
    assert changes_since_last_version(draft)
    comment.delete()
    assert not changes_since_last_version(draft)


def test_a_redraft_changes_only_sentences_relying_on_a_rejected_fact(site, user, script):
    draft = first_draft(site, user, script)
    set_rejected(user, draft.facts.get(key="F2"), True)
    script.provider = Script({
        "replacements": {
            "S1": [{"text": "The AI tried to rewrite an accepted sentence.", "facts": ["F1"]}],
            "S2": [{"text": "Crews were redeployed to other work.", "facts": []}],
        },
        "additions": [{"after": "S4", "heading": "", "sentences": [{"text": "The Contractor relies on its notice.", "facts": []}]}],
        "facts": [],
    })
    write_version(str(draft.pk))
    draft.refresh_from_db()
    assert sentences(draft) == [
        ("The slewing gearbox failed on 9 December.", ["F1"]),  # Accepted text stays exactly as it was.
        ("Crews were redeployed to other work.", []),
        ("The crane was struck by lightning.", []),
        ("The Contractor reserves its rights.", []),
        ("The Contractor relies on its notice.", []),
    ]
    assert list(draft.versions.values_list("number", flat=True).order_by("number")) == [1, 2]
    assert not changes_since_last_version(draft)


def test_a_rejected_fact_never_comes_back(site, user, script):
    draft = first_draft(site, user, script)
    set_rejected(user, draft.facts.get(key="F2"), True)
    script.provider = Script({
        "replacements": {"S2": [{"text": "Crews waited three days.", "facts": ["N1"]}, {"text": "Standby again.", "facts": ["F2"]}]},
        "additions": [],
        # The same words from the same record, offered as a new fact.
        "facts": [{"key": "N1", "statement": "Crews waited", "source": "R2", "quote": "were on standby for 3 days"}],
    })
    write_version(str(draft.pk))
    draft.refresh_from_db()
    texts = [text for text, _ in sentences(draft)]
    assert "Crews waited three days." not in texts and "Standby again." not in texts
    assert draft.facts.count() == 2  # No new fact was saved.


def test_the_rejection_is_named_to_the_ai_and_affected_sentences_are_marked(site, user, script):
    draft = first_draft(site, user, script)
    set_rejected(user, draft.facts.get(key="F2"), True)
    script.provider = Script({"replacements": {}, "additions": [], "facts": []})
    write_version(str(draft.pk))
    prompt = script.provider.prompts[0]
    assert "[S2] AFFECTED Two crews stood by for three days." in prompt
    assert "[S1] The slewing gearbox" in prompt and "Two lifting crews were on standby for 3 days" in prompt.split("<rejected_facts>")[1]


def test_facts_from_comments_are_kept_but_count_as_unsourced(site, user, script):
    from drafting.serializers import draft_data

    draft = first_draft(site, user, script)
    add_comment(user, draft, "The standby cost was AED 18,000.")
    script.provider = Script({
        "replacements": {}, "facts": [{"key": "N1", "statement": "Standby cost AED 18,000", "source": "U1", "quote": "AED 18,000"}],
        "additions": [{"after": "S2", "sentences": [{"text": "The standby cost AED 18,000.", "facts": ["N1"]}]}],
    })
    write_version(str(draft.pk))
    added = next(s for sec in draft_data(draft, user)["version"]["sections"] for s in sec["sentences"] if "18,000" in s["text"])
    assert added["unsourced"] and added["from_comments"] and added["facts"] == ["F3"]


def test_an_ai_failure_is_saved_on_the_draft(site, user, script):
    from core.ai import AIServiceError

    class Down:
        def complete(self, *args):
            raise AIServiceError("down")

        def embed(self, texts):
            return []

    script.provider = Down()
    draft = Draft.objects.create(project=site.event.project, kind="rfi", event=site.event, author=user)
    write_version(str(draft.pk))
    draft.refresh_from_db()
    assert draft.status == "failed" and "Try again" in draft.error and not draft.versions.exists()


def test_rfi_and_claim_instructions_are_applied_automatically(site, user, script):
    draft = first_draft(site, user, script)
    assert "Draft a fully detailed claim about the event" in script.provider.prompts[0]
    script.provider = Script(FIRST)
    rfi = Draft.objects.create(project=site.event.project, kind="rfi", event=site.event, author=user)
    write_version(str(rfi.pk))
    assert "Draft a request for information" in script.provider.prompts[0]
    assert draft.title
