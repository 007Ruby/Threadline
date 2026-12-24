"""Undoing a rejection after a redraft: the fact stays listed, Redraft re-enables, and the next draft may use it."""
import pytest

from drafting.conftest import Script
from drafting.models import Draft
from drafting.serializers import draft_data
from drafting.services import changes_since_last_version, set_rejected
from drafting.test_writer import FIRST
from drafting.writer import write_version

pytestmark = pytest.mark.django_db


@pytest.fixture
def redrafted(site, user, script):
    """A claim whose standby fact (F2) was rejected and redrafted away."""
    script.provider = Script(FIRST)
    draft = Draft.objects.create(project=site.event.project, kind="claim", event=site.event, author=user)
    write_version(str(draft.pk))
    set_rejected(user, draft.facts.get(key="F2"), True)
    script.provider = Script({"replacements": {"S2": []}, "additions": [], "facts": []})
    write_version(str(draft.pk))
    draft.refresh_from_db()
    return draft


def sentences(draft):
    return [(s["text"], s["facts"]) for sec in draft.current().content["sections"] for s in sec["sentences"]]


def test_a_rejected_fact_is_still_listed_after_the_redraft(redrafted, user):
    body = draft_data(redrafted, user)
    assert body["facts"]["F2"]["rejected"] is True
    assert not any("F2" in s["facts"] for sec in body["version"]["sections"] for s in sec["sentences"])


def test_undoing_it_enables_redraft_and_redoing_it_disables_it(redrafted, user):
    fact = redrafted.facts.get(key="F2")
    assert not changes_since_last_version(redrafted)
    set_rejected(user, fact, False)
    assert changes_since_last_version(redrafted)
    set_rejected(user, fact, True)
    assert not changes_since_last_version(redrafted)


def test_the_next_redraft_is_told_and_may_use_it_again(redrafted, user, script):
    set_rejected(user, redrafted.facts.get(key="F2"), False)
    script.provider = Script({
        "replacements": {}, "facts": [],
        "additions": [{"after": "S1", "sentences": [{"text": "Two crews stood by for three days.", "facts": ["F2"]}]}],
    })
    write_version(str(redrafted.pk))
    prompt = script.provider.prompts[0]
    assert "<restored_facts>\n[F2] Two crews on standby for 3 days" in prompt
    assert ("Two crews stood by for three days.", ["F2"]) in sentences(redrafted)


def test_until_then_the_ai_cant_use_it(redrafted, user, script):
    from drafting.services import add_comment

    add_comment(user, redrafted, "Add the standby.")
    script.provider = Script({
        "replacements": {}, "facts": [],
        "additions": [{"after": "S1", "sentences": [{"text": "Two crews stood by for three days.", "facts": ["F2"]}]}],
    })
    write_version(str(redrafted.pk))
    assert "Two crews stood by for three days." not in [text for text, _ in sentences(redrafted)]
    assert "<restored_facts>\nNone." in script.provider.prompts[0]


def test_a_restored_fact_is_still_sent_until_the_redraft(redrafted, user):
    set_rejected(user, redrafted.facts.get(key="F2"), False)
    body = draft_data(redrafted, user)
    assert body["version"]["rejected_facts"] == ["F2"] and body["facts"]["F2"]["rejected"] is False
