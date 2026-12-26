from io import StringIO

import pytest
from django.core.management import call_command
from django.test import override_settings

from core import practice_data as practice
from core.practice_tracking import EXTRA_EVENTS
from projects.models import Project
from projects.services import create_project
from records.models import AISuggestion, EmailDetail, Event, Item
from records.selectors import inbox_items, item_tab

pytestmark = pytest.mark.django_db
GMAIL = "ruby@gmail.example"


def seed(**options):
    out = StringIO()
    with override_settings(DEBUG=True):
        call_command("seed_practice", username="oid-1", email=GMAIL, stdout=out, **options)
    return out.getvalue()


def project(user):
    return Project.objects.get(owner=user, name=practice.PROJECT["name"])


def tabs(user):
    return {item.title: item_tab(item) for item in inbox_items(project(user), user)}


def test_waiting_emails_arrive_in_the_inbox_as_if_emailed(user):
    assert "Delivered 27 practice emails, waiting in the inbox." in seed(emails="waiting")
    found = tabs(user)
    assert found["Minutes of Progress Meeting No. 18"] in {"action", "not_relevant"}
    assert found["Lunch Thursday?"] == "you"
    minutes = EmailDetail.objects.get(item__title="Minutes of Progress Meeting No. 18", item__project=project(user))
    assert minutes.from_to_cc["from"].startswith("Layla Nasser") and minutes.direction == "received"
    reply = Item.objects.get(project=project(user), title="RE: Building D dewatering — weekly records")
    assert reply.responds_to.title == "Building D dewatering — weekly records"
    invoice = Item.objects.get(project=project(user), owner=user, title__startswith="Invoice INV-2291")
    assert "Total due: AED 52,920.00" in invoice.attachments.get().text
    # Every email went through the real intake, so each has a suggestion.
    assert AISuggestion.objects.filter(project=project(user), item__isnull=False).count() >= 18


def test_filed_emails_are_sorted_into_their_events(user):
    assert "filed into their events" in seed(emails="filed")
    events = Event.objects.filter(project=project(user))
    assert sorted(e.title for e in events if e.title not in {s["title"] for s in practice.EVENTS} | set(EXTRA_EVENTS)) == [
        "Late Level 12 transfer slab drawings", "Lobby floor change (EI-047)", "Northern access road closure", "Rebar price increase",
    ]
    minutes = Item.objects.get(project=project(user), title="Minutes of Progress Meeting No. 18")
    assert minutes.event_links.filter(unlinked_at__isnull=True).count() == 4
    found = tabs(user)
    assert found["Your parcel is on its way"] == "not_relevant"
    assert found["Notice of claim under Sub-Clause 20.1 — closure of the northern access road"] == "you"
    # Only the unfiled crane hire email waits, kept for trying Draft response.
    assert {title for title, tab in found.items() if tab == "action"} == {"Mobile crane hire — extend to 31 December?"}


def test_reset_starts_the_practice_project_again(user):
    seed(emails="filed")
    first = project(user).pk
    assert "Add --reset" in seed()
    seed(reset=True)
    assert project(user).pk != first
    assert Project.objects.filter(owner=user, name=practice.PROJECT["name"]).count() == 1
    assert not Item.objects.filter(project=project(user), title="Lunch Thursday?").exists()


@pytest.mark.parametrize("emails", ["waiting", "filed"])
def test_practice_emails_reach_the_practice_project_when_you_have_others(user, emails):
    create_project(user, name="Marina Heights", employer_name="", contractor_name="", engineer_name="")
    seed(emails=emails)
    assert "choose_project" not in tabs(user).values()
    assert not Item.objects.filter(owner=user).exclude(project=project(user)).exists()
    if emails == "filed":
        assert [title for title, tab in tabs(user).items() if tab == "action"] == ["Mobile crane hire — extend to 31 December?"]
