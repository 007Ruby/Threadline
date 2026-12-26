"""An email that turns a claim down is asked about, and saying yes only records it."""
from datetime import date

import pytest
from django.utils import timezone

from projects.models import MailboxConnection
from records import services
from records.intake import receive_email
from tracking import disputes, whats_next
from tracking.test_claim_outcomes import act, claimed  # noqa: F401

SAID = "We have reviewed your submission. Your claim is rejected, as the works were not delayed. Regards, Layla"


@pytest.fixture
def email(claimed, user):  # noqa: F811
    box = MailboxConnection.objects.create(project=claimed.project, user=user, address="ruby@gulf.test", connected_at=timezone.now())

    def deliver(body, day="20 Nov", sent=False):
        people = ("ruby@gulf.test", "l@engineer.example") if sent else ("l@engineer.example", "ruby@gulf.test")
        raw = f"From: {people[0]}\nTo: {people[1]}\nSubject: Gate 4 detour\nMessage-ID: <{day}{sent}@x>\nDate: {day} 2026 08:00:00 +0400\n\n{body}"
        item, _ = receive_email(box, raw.encode())
        services.file_item(user, item, [claimed.event])
        return item

    return deliver


def items(issue, user):
    return whats_next.for_event(issue.event, user)["items"]


def cards(issue, user):
    return [i["card"] for i in items(issue, user) if i["kind"] == "card" and i["card"]["type"] == "claim_rejected"]


def test_the_sentence_that_says_no_is_quoted(claimed, user, email):  # noqa: F811
    email(SAID)
    [card] = cards(claimed, user)
    assert card["title"] == "Did the Engineer reject this claim?" and card["sources"][0]["quote"] == "Your claim is rejected, as the works were not delayed."
    assert card["edits"][0]["ai_value"] == "2026-11-20" and not any(i["kind"] == "outcome" for i in items(claimed, user))
    assert disputes.stage(claimed) is None  # Nothing changes until someone says yes.


def test_saying_yes_asks_what_to_do_next(claimed, user, email):  # noqa: F811
    from conftest import api_client

    email(SAID)
    [card] = cards(claimed, user)
    url = f"/api/projects/{claimed.project_id}/suggestions/{card['id']}/"
    api_client(user).post(url + "edit/", {"values": {"rejected_on": "2026-11-18"}}, format="json")
    assert api_client(user).post(url + "accept/", {}, format="json").status_code == 200
    assert disputes.dates(claimed)["rejected"] == date(2026, 11, 18) and disputes.stage(claimed) == "rejected"
    assert cards(claimed, user) == []


@pytest.mark.parametrize(("body", "options"), [
    ("Your claim is under review.", {}), ("We reject the delivery of the wrong tiles.", {}), (SAID, {"day": "20 Oct"}), (SAID, {"sent": True}),
])
def test_other_emails_ask_nothing(claimed, user, email, body, options):  # noqa: F811
    email(body, **options)
    assert cards(claimed, user) == []


def test_once_its_recorded_it_isnt_asked_again(claimed, user, email):  # noqa: F811
    act(user, claimed, "reject", on_date="2026-11-20")
    email(SAID)
    assert cards(claimed, user) == []
