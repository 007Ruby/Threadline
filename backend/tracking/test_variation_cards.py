"""An email that looks like your price, or the answer to it, opens a form that's already filled in."""
from datetime import date
from types import SimpleNamespace

import pytest
from django.utils import timezone

from conftest import api_client
from projects.models import MailboxConnection, ProjectMembership
from records import services
from records.intake import receive_email
from records.models import AISuggestion
from tracking import reading, variations


def said(monkeypatch, text, **kwargs):
    monkeypatch.setattr(reading, "item_text", lambda item: text)
    return reading.read_change(SimpleNamespace(), **kwargs)


@pytest.mark.parametrize(("text", "amount", "days", "answer"), [
    ("We agree your price of AED 90,000 and an extension of 6 days.", "90000.00", 6, "agreed"),
    ("Your price is not accepted. We assess the change at AED 205,000, with no extension of time.", "205000.00", 0, "less"),
    ("Accepted. Please reply within 14 days.", None, None, "agreed"),
    ("You asked for AED 310,000. We approve AED 205,000.", None, None, "agreed"),  # Two amounts: the person says which.
    ("Thank you, received.", None, None, ""),
    ("The drains are in the specification, so this is not considered a variation. Please proceed.", None, None, "not_variation"),
    ("The Employer has decided not to proceed with the canopy.", None, None, "cancelled"),
])
def test_only_what_is_clear_is_filled_in(monkeypatch, text, amount, days, answer):
    found = said(monkeypatch, text, answering=True)
    assert (found["amount"], found["days"], found["answer"]) == (amount, days, answer)


@pytest.fixture
def thread(project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    box = MailboxConnection.objects.create(project=project, user=user, address="ruby@gulf.test", connected_at=timezone.now())
    variation = variations.add(user, project, "Rooftop plant move", instructed_on=date(2026, 11, 9))

    def email(subject, body, day, sent=False):
        people = ("ruby@gulf.test", "l@engineer.example") if sent else ("l@engineer.example", "ruby@gulf.test")
        raw = f"From: {people[0]}\nTo: {people[1]}\nSubject: {subject}\nMessage-ID: <{day}@x>\nDate: {day} 2026 08:00:00 +0400\n\n{body}"
        item, _ = receive_email(box, raw.encode())
        services.file_item(user, item, [variation.event])
        return item

    return SimpleNamespace(variation=variation, email=email, url=f"/api/projects/{project.pk}/events/{variation.event_id}/next/", client=api_client(user), project=project)


def top(thread):
    return thread.client.get(thread.url).json()["items"]


def accept(thread, card, form):
    return thread.client.post(f"/api/projects/{thread.project.pk}/suggestions/{card['id']}/accept/", {"form": form}, format="json")


def test_your_price_then_the_answer_are_each_checked_and_recorded(thread):
    thread.email("Proposal for the rooftop plant", "Our price is AED 310,000 with 9 additional days.", "12 Nov", sent=True)
    card = next(s for s in top(thread) if s["kind"] == "card")["card"]
    assert card["type"] == "variation_priced" and card["form"]["amount"] == "310000.00" and card["form"]["days"] == 9
    assert card["form"]["quote"] == "Our price is AED 310,000 with 9 additional days." and card["event"]["id"] == str(thread.variation.event_id)
    assert not any(s["kind"] == "price" for s in top(thread))  # The question stands in for the step.
    assert accept(thread, card, {"on": "2026-11-12", "amount": "310000", "days": 9}).status_code == 200
    thread.email("RE: Proposal", "We assess the change at AED 205,000. No extra time is agreed.", "24 Dec")
    card = next(s for s in top(thread) if s["kind"] == "card")["card"]
    assert card["type"] == "variation_answered" and card["form"]["answer"] == "less" and card["form"]["asked"] == {"amount": 310000.0, "days": 9, "on": "2026-11-12"}
    accept(thread, card, {"on": "2026-12-24", "amount": "205000", "days": 0, "answer": "less"})
    thread.variation.refresh_from_db()
    assert variations.stage(thread.variation) == "decide" and thread.variation.agreed_days == 0


def test_nothing_is_recorded_without_a_checked_answer(thread):
    variations.record_price(thread.variation.project.owner, thread.variation, date(2026, 11, 12), "310000", 9)
    thread.email("RE: Proposal", "We agree.", "24 Dec")
    card = next(s for s in top(thread) if s["kind"] == "card")["card"]
    assert accept(thread, card, {"on": "2026-12-24", "amount": None}).status_code == 400
    assert AISuggestion.objects.get(pk=card["id"]).status == "pending"


def test_a_rejected_card_does_not_come_back(thread):
    thread.email("Cost of scaffolding", "Attached.", "12 Nov", sent=True)
    card = next(s for s in top(thread) if s["kind"] == "card")["card"]
    thread.client.post(f"/api/projects/{thread.project.pk}/suggestions/{card['id']}/dismiss/", {"reason": "other"}, format="json")
    kinds = [s["kind"] for s in top(thread)]
    assert "card" not in kinds and "price" in kinds
