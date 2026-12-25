"""The practice seed's two-person project, checked against what the practice seed guide says each person sees."""
from io import StringIO

import pytest
from django.core.management import call_command
from django.test import override_settings

from accounts.models import User
from conftest import api_client
from core import practice_data as practice
from core.practice_tracking import EXTRA_EVENTS
from projects.models import Project
from records.models import Item
from tracking.models import Payment

pytestmark = pytest.mark.django_db
GMAIL = "ruby@gmail.example"


def seed(emails):
    with override_settings(DEBUG=True, AI_PROVIDER="fake"):
        call_command("seed_practice", username="oid-1", email=GMAIL, emails=emails, stdout=StringIO())


@pytest.fixture
def people(user):
    """Seeds lazily: each test calls seed() with its mode, then reads as Ruby and as Noor through the API."""
    def view(mode):
        seed(mode)
        project = Project.objects.get(owner=user, name=practice.PROJECT["name"])
        noor = User.objects.get(username="noor")
        return project, api_client(user), api_client(noor), noor
    return view


def ipc7(project):
    return Payment.objects.get(project=project, asked_amount=4850000)


def timeline(client, project, title):
    events = client.get(f"/api/projects/{project.pk}/events/").json()
    event = next(e for e in events if e["title"] == title)
    detail = client.get(f"/api/projects/{project.pk}/events/{event['id']}/").json()
    return [entry["title"] for entry in detail["timeline"]], event["item_count"]


HIRE = "Mobile crane hire — extend to 31 December?"  # Left unfiled on purpose, for Draft response.


def inbox(client, project):
    return {item["title"]: item for item in client.get(f"/api/projects/{project.pk}/items/").json()}


def test_noor_can_sign_in_with_the_printed_password(people):
    _, _, _, noor = people("none")
    assert noor.check_password(practice.COLLEAGUE["password"]) and noor.display_name == "Noor Khalil"


def test_none_mode_private_history_shows_only_to_its_owner(people):
    project, ruby, noor, _ = people("none")
    ruby_gw, ruby_count = timeline(ruby, project, "Unforeseen groundwater at Building D")
    noor_gw, noor_count = timeline(noor, project, "Unforeseen groundwater at Building D")
    assert (ruby_count, noor_count) == (4, 5)
    assert "Groundwater claim — our advice (privileged)" in noor_gw and "Groundwater claim — our advice (privileged)" not in ruby_gw
    # The crane event: the site report and the shared site note with its photo, plus Ruby's private service record.
    assert timeline(ruby, project, "Tower crane TC-1 breakdown")[1] == 3
    assert timeline(noor, project, "Tower crane TC-1 breakdown")[1] == 2
    # Each inbox holds only its owner's history, and nobody sees the other's. Only the unfiled crane hire email,
    # kept for trying Draft response, waits in Action required.
    noor_inbox, ruby_inbox = inbox(noor, project), inbox(ruby, project)
    waiting = {title for title, item in [*noor_inbox.items(), *ruby_inbox.items()] if item["tab"] == "action"}
    assert waiting == {HIRE}
    assert set(noor_inbox) == {"Interim Statement No. 7", "Interim Payment Certificate No. 7", "Groundwater claim — our advice (privileged)"}
    assert ruby_inbox["Office parking passes for January"]["tab"] == "not_relevant"
    assert not set(noor_inbox) & set(ruby_inbox)
    advice = Item.objects.get(project=project, title__startswith="Groundwater claim — our advice")
    assert "60 to 70 percent" in advice.attachments.get().text


def test_waiting_mode_shows_no_duplicate_until_ruby_shares(people):
    project, ruby, noor, _ = people("waiting")
    mine = inbox(noor, project)
    assert mine["IPC 7 deductions — what we need to release them"]["duplicate"] is None
    # Her reply threads onto her own unfiled copy, never Ruby's, so it has no events to follow.
    reply = Item.objects.get(project=project, title="RE: IPC 7 deductions — what we need to release them", owner__username="noor")
    assert reply.responds_to.owner.username == "noor" and not reply.responds_to.event_links.exists()
    scanned = Item.objects.get(project=project, title="Pumping logs, Building D, 18 Nov to 8 Dec").attachments.get()
    assert scanned.text_source == "ocr" and scanned.pages == 2
    assert mine["Bank details changed for INV-2291 — action needed today"]["suspicious_reason"]
    # Ruby files E3, and Noor's copy now warns.
    original = Item.objects.get(project=project, owner__username="oid-1", title="IPC 7 deductions — what we need to release them")
    event = {"id": str(ipc7(project).file_id)}
    ruby.post(f"/api/projects/{project.pk}/items/{original.pk}/link/", {"event_ids": [event["id"]]}, format="json")
    assert inbox(noor, project)["IPC 7 deductions — what we need to release them"]["duplicate"]["how"] == "exact"


def test_filed_mode_matches_the_guide(people):
    project, ruby, noor, _ = people("filed")
    titles = {e["title"] for e in noor.get(f"/api/projects/{project.pk}/events/").json()}
    assert len(titles) == 7 + len(EXTRA_EVENTS) and titles == {e["title"] for e in ruby.get(f"/api/projects/{project.pk}/events/").json()}
    ruby_gw, ruby_count = timeline(ruby, project, "Unforeseen groundwater at Building D")
    noor_gw, noor_count = timeline(noor, project, "Unforeseen groundwater at Building D")
    assert (ruby_count, noor_count) == (8, 10)
    assert "Pumping logs, Building D, 18 Nov to 8 Dec" in noor_gw and "Pumping logs, Building D, 18 Nov to 8 Dec" not in ruby_gw
    # IPC 7 is a payment, with its own emails: the statement, the IPC, E3, E10, N4 and N9.
    records = ruby.get(f"/api/projects/{project.pk}/payments/{ipc7(project).pk}/").json()["timeline"]
    assert len([r for r in records if r["kind"] == "email"]) == 6 and not any("IPC 7" in title for title in titles)
    mine = inbox(noor, project)
    set_aside = {title for title, item in mine.items() if item["tab"] == "not_relevant"}
    assert set_aside == {
        "IPC 7 deductions — what we need to release them", "Invoice INV-2291 — dewatering pump hire, Building D",
        "FW: Level 12 transfer slab — still no reinforcement drawings", "Bank details changed for INV-2291 — action needed today",
        "Your membership renews next week",
    }
    assert mine["FW: Level 12 transfer slab — still no reinforcement drawings"]["duplicate_of"]["title"].startswith("Level 12")
    assert not any(item["tab"] == "action" for item in mine.values())
    assert {title for title, item in inbox(ruby, project).items() if item["tab"] == "action"} == {HIRE}
