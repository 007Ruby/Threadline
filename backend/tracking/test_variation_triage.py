"""Emails about a change to the work find their variation, or suggest a new one for a person to confirm."""
import json
from datetime import date

import pytest
from django.utils import timezone

from conftest import api_client
from drafting.conftest import Script
from projects.models import MailboxConnection, ProjectMembership
from records.intake import receive_email
from records.models import AISuggestion
from records.triage import suggest_placement
from tracking import variations
from tracking.models import Variation


@pytest.fixture
def mailbox(project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    return MailboxConnection.objects.create(project=project, user=user, address="ruby@gulf.test", connected_at=timezone.now())


def email(mailbox, subject, body="Please see below."):
    raw = f"From: Layla <l@engineer.example>\nTo: ruby@gulf.test\nSubject: {subject}\nMessage-ID: <a@x>\nDate: 14 Dec 2026 08:00:00 +0400\n\n{body}"
    return receive_email(mailbox, raw.encode())[0]


def test_its_reference_is_enough_without_the_ai(project, user, mailbox):
    variation = variations.add(user, project, "Podium waterproofing", reference="EI 44")
    item = email(mailbox, "Comments on EI-044")
    suggestion = AISuggestion.objects.get(item=item, status="pending")
    assert suggestion.event == variation.event and suggestion.reason == "It mentions EI 44, which is this variation."


def test_a_reference_on_two_variations_is_left_to_the_ai(project, user, mailbox):
    for title in ("Podium", "Planters"):
        variations.add(user, project, title, reference="EI-044")
    assert AISuggestion.objects.get(item=email(mailbox, "Comments on EI-044"), status="pending").type == "new_event"


def test_the_ai_can_name_a_variation_and_reads_what_is_recorded(project, user, mailbox):
    variation = variations.add(user, project, "Podium waterproofing", instructed_on=date(2026, 12, 14))
    item = email(mailbox, "The podium membrane")
    ai = Script({"decision": "existing_event", "events": ["E1"], "reason": "It answers the price for E1."})
    found = suggest_placement(item, ai)
    assert found.event == variation.event and found.reason == 'It answers the price for "Podium waterproofing".'
    assert "[E1] Podium waterproofing: no description Podium waterproofing: Price not sent." in ai.prompts[0]


def test_a_new_change_is_suggested_as_a_variation_for_a_person_to_confirm(project, user, mailbox):
    item = email(mailbox, "Replace the lobby stone")
    suggest_placement(item, Script(json.dumps({"decision": "new_variation", "title": "Lobby stone", "description": "Granite replaces marble.", "reason": "It changes the agreed stone."})))
    [row] = [row for row in api_client(user).get(f"/api/projects/{project.pk}/items/").json() if row["id"] == str(item.pk)]
    assert row["suggestion"]["is_variation"] is True and row["suggestion"]["title"] == "Lobby stone"
    assert not Variation.objects.exists()  # Nothing is made until someone says so.


def test_filing_under_it_counts_as_following_the_suggestion(project, user, mailbox):
    item = email(mailbox, "Replace the lobby stone")
    suggestion = suggest_placement(item, Script({"decision": "new_variation", "title": "Lobby stone", "reason": "A change."}))
    client, base = api_client(user), f"/api/projects/{project.pk}/"
    made = client.post(base + "events/", {"title": "Lobby stone", "type": "variation", "suggestion_id": str(suggestion.pk)}, format="json").json()
    assert client.post(base + f"items/{item.pk}/link/", {"event_ids": [made["id"]]}, format="json").status_code == 200
    suggestion.refresh_from_db()
    assert suggestion.status == "accepted"
    assert [row["title"] for row in client.get(base + f"events/{made['id']}/").json()["timeline"]] == ["Replace the lobby stone"]
