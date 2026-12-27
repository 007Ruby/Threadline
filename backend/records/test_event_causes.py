"""A suggested new event says what caused it, in the email's own words, or leaves it for a person to pick."""
import pytest
from django.utils import timezone

from conftest import api_client
from drafting.conftest import Script
from projects.models import MailboxConnection, ProjectMembership
from records.event_types import MEANS
from records.intake import receive_email
from records.models import Event
from records.triage import INSTRUCTIONS, suggest_placement

BODY = "Drawing A-204 shows timber doors at Level 3, but the specification asks for steel. Please advise."


@pytest.fixture
def email(project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    mailbox = MailboxConnection.objects.create(project=project, user=user, address="ruby@gulf.test", connected_at=timezone.now())

    def arrive(subject="Level 3 doors", body=BODY):
        raw = f"From: Site <s@gulf.test>\nTo: ruby@gulf.test\nSubject: {subject}\nMessage-ID: <a@x>\nDate: 14 Dec 2026 08:00:00 +0400\n\n{body}"
        return receive_email(mailbox, raw.encode())[0]

    return arrive


def suggested(user, item, **reply):
    if reply:
        suggest_placement(item, Script({"decision": "new_event", "title": "Level 3 doors", "description": "", "reason": "Nothing listed fits.", **reply}))
    rows = api_client(user).get(f"/api/projects/{item.project_id}/items/").json()
    return next(row["suggestion"] for row in rows if row["id"] == str(item.pk))


def test_the_cause_comes_with_the_words_that_show_it(user, email):
    found = suggested(user, email(), type="information_delay", type_quote="but the specification asks for steel")
    assert (found["cause"], found["cause_label"]) == ("information_delay", "Information delay") and found["cause_quote"] == "but the specification asks for steel"


@pytest.mark.parametrize("reply", [
    {"type": "variation", "type_quote": "you are instructed to change the doors"},  # Not in the email.
    {"type": "weather", "type_quote": "but the specification asks for steel"}, {"type": None, "type_quote": None}, {"type": "variation", "type_quote": "doors"},
])
def test_a_cause_the_email_does_not_show_is_left_for_a_person(user, email, reply):
    found = suggested(user, email(), **reply)
    assert found["cause"] is None and found["title"] == "Level 3 doors"


def test_other_comes_with_a_name(user, email):
    found = suggested(user, email("Hoarding down", "Last night's storm blew the hoarding down."), type="other", type_quote="storm blew the hoarding down", type_name="Storm damage")
    assert found["cause_label"] == "Storm damage" and found["cause_name"] == "Storm damage"


def test_a_change_only_said_out_loud_is_marked_as_that(user, email):
    item = email("Site walk", "The Engineer asked me to change the locks while we walked the site.")
    assert suggested(user, item, type="variation", type_quote="asked me to change the locks", told="verbally")["in_writing"] is False
    assert suggested(user, item, type="variation", type_quote="asked me to change the locks", told="in writing")["in_writing"] is True


def test_without_the_ai_only_a_numbered_instruction_is_recognised(user, email):
    assert suggested(user, email("Engineer's Instruction EI-051"))["cause"] == "variation"


def test_an_unnumbered_email_without_the_ai_is_left_open(user, email):
    assert suggested(user, email())["cause"] is None


def test_the_prompt_explains_every_type_and_the_drawings_rule():
    assert set(MEANS) == set(Event.Type) and all(f'"{key}"' in INSTRUCTIONS for key in Event.Type.values)
    assert 'Drawings and a specification that don\'t match are "information_delay"' in INSTRUCTIONS and "Pick the cause, not the effect" in INSTRUCTIONS
