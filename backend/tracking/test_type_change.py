"""When the cause turns out to be something else, a card says so, quoting the record that shows it."""
from datetime import date

import pytest

from drafting.conftest import Script
from records import services
from tracking import suggestions, variations
from tracking.suggest_ai import suggest_for_event

ANSWERED = date(2026, 12, 18)
TOLD = "Change the Level 3 doors to steel, as the specification says."


@pytest.fixture
def event(project, user):
    made = services.create_event(user, project, title="Level 3 doors", type="information_delay", occurred_on=date(2026, 12, 14))
    for title, body, on in (("Doors don't match", "The drawings show timber and the specification steel.", date(2026, 12, 14)), ("RFI-12 answer", TOLD, ANSWERED)):
        services.file_item(user, services.create_manual_item(user, project, title, body, on), [made])
    return made


def ask(event, **proposal):
    found = {"type": "type_change", "to": "variation", "sources": [{"record": "R2", "quote": "Change the Level 3 doors to steel"}], "reason": "The answer changes the doors.", **proposal}
    script = Script({"suggestions": [found]})
    return suggest_for_event(event, script), script


def test_an_answer_that_changes_the_work_asks_if_it_is_now_a_variation(event, user):
    [found], script = ask(event)
    card = suggestions.card(found, user)
    assert card["title"] == "Is this now a variation?" and card["sources"][0]["quote"] == "Change the Level 3 doors to steel"
    assert "Level 3 doors (Open, Information delay)" in script.prompts[0]
    suggestions.accept(user, found)
    event.refresh_from_db()
    assert event.type == "variation" and variations.of(event).instructed_on == ANSWERED  # Not the day the question began.
    assert event.item_links.count() == 2


@pytest.mark.parametrize("wrong", [
    {"to": "information_delay"}, {"to": "other"}, {"to": "weather"}, {"sources": [{"record": "R2", "quote": "you are instructed to add a door"}]},
])
def test_one_that_changes_nothing_or_misquotes_is_dropped(event, wrong):
    assert ask(event, **wrong)[0] == []


def test_it_goes_once_someone_changes_the_type_themselves(event, user):
    ask(event)
    assert len(suggestions.pending(event.project, user, event)) == 1
    services.update_event(user, event, type="variation")
    assert suggestions.pending(event.project, user, event) == []


def test_saying_no_to_one_type_still_allows_another(event, user):
    [found], _ = ask(event)
    suggestions.dismiss(user, found, "other")
    assert ask(event)[0] == []
    [other], _ = ask(event, to="site_conditions")
    assert suggestions.card(other, user)["title"] == "Is this about site conditions?"
