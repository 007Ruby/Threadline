"""What's next on an event: only what it needs now, most urgent first, and often nothing at all."""
from datetime import timedelta

import pytest
from django.utils import timezone

from conftest import api_client
from drafting.models import Draft
from projects.models import MailboxConnection, ProjectMembership
from records import services
from records.models import AISuggestion, EmailDetail, Item
from tracking import issues, sending, suggestions, whats_next
from tracking.models import ContractDate, Issue


@pytest.fixture
def today():
    return timezone.localdate()


@pytest.fixture
def event(project, user, today):
    """Water found ten days ago, with the contract's dates confirmed."""
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    for rule, days, start in (("notice", 28, "aware"), ("detailed_claim", 42, "aware"), ("rfi_reply", 7, "rfi_sent")):
        ContractDate.objects.create(project=project, rule=rule, state="period", period_days=days, counted_from=start, confirmed_by=user,
                                    source_label="Sub-Clause 20.1", source_quote="not later than 28 days")
    event = services.create_event(user, project, title="Groundwater")
    services.file_item(user, services.create_manual_item(user, project, "Hit water at -4.2 m", "", today - timedelta(days=10)), [event])
    return event


def items(event, user):
    return whats_next.for_event(event, user)["items"]


def test_an_event_that_needs_nothing_has_an_empty_list(event, user):
    assert api_client(user).get(f"/api/projects/{event.project_id}/events/{event.pk}/next/").json() == {"items": [], "settled": [], "dispute": None}


def test_a_notice_shows_its_due_date_and_everything_behind_it(event, user, today):
    issues.start(user, event, Issue.Kind.NOTICE)
    first, aware = items(event, user)
    assert first["subject"] == "Notice" and first["document"] == "notice" and first["due_date"] == today + timedelta(days=18)
    assert first["why"]["clause"]["label"] == "Sub-Clause 20.1" and first["why"]["record"]["title"] == "Hit water at -4.2 m"
    assert first["why"]["days"] == 28 and first["why"]["start"] == today - timedelta(days=10)
    assert aware["kind"] == "aware" and aware["aware_on"] == today - timedelta(days=10)


def test_the_steps_follow_what_was_sent(event, user, today):
    issue = issues.start(user, event, Issue.Kind.NOTICE)
    issues.confirm_aware(user, issue, today - timedelta(days=10))
    sending.mark_sent(user, event.project, kind="notice", title="Notice", sent_on=today, event=event)
    [question] = items(event, user)  # One thing at a time: the claim's own date is in the question, not a second entry.
    assert question["kind"] == "want_claim" and "A full claim would be due by" in question["text"]
    issue.refresh_from_db()
    issues.decide_claim(user, issue, True)
    [claim] = items(event, user)
    assert claim["subject"] == "Fully detailed claim" and claim["due_date"] == today + timedelta(days=32)


def test_your_own_draft_turns_write_into_continue(event, user, colleague):
    issues.start(user, event, Issue.Kind.NOTICE)
    ProjectMembership.objects.create(project=event.project, user=colleague, role="member")
    draft = Draft.objects.create(project=event.project, event=event, author=user, kind="notice")
    assert items(event, user)[0]["progress"] == {"state": "draft", "draft_id": str(draft.pk)}
    assert items(event, colleague)[0]["progress"] == {"state": "new"}  # Drafts are private.


def _sent_email(event, user, today, title):
    item = Item.objects.create(project=event.project, owner=user, type=Item.Type.EMAIL, title=title, body="", occurred_at=timezone.now() - timedelta(days=5),
                               created_by=user)
    box, _ = MailboxConnection.objects.get_or_create(project=event.project, user=user, defaults={"connected_at": timezone.now()})
    EmailDetail.objects.create(item=item, mailbox=box, direction="sent", from_to_cc={"to": ["engineer@example.com"]})
    services.file_item(user, item, [event])
    return item


def test_a_sent_email_that_looks_like_the_notice_is_asked_about(event, user, today):
    issue = issues.start(user, event, Issue.Kind.NOTICE)
    issues.confirm_aware(user, issue, today - timedelta(days=10))
    _sent_email(event, user, today, "Notice under Sub-Clause 20.1, groundwater")
    [question] = items(event, user)  # In place of "Send a notice", which would be wrong.
    assert question["title"] == "Is this your notice?" and "You sent “Notice under Sub-Clause 20.1, groundwater”" in question["text"]
    suggestions.accept(user, AISuggestion.objects.get(type="mark_sent"))
    assert [i["kind"] for i in items(event, user)] == ["want_claim"]


def test_saying_no_brings_the_step_back_and_it_never_asks_again(event, user, today):
    issue = issues.start(user, event, Issue.Kind.NOTICE)
    issues.confirm_aware(user, issue, today - timedelta(days=10))
    _sent_email(event, user, today, "Notice of delivery, pumps")
    items(event, user)
    suggestions.dismiss(user, AISuggestion.objects.get(type="mark_sent"), "other")
    assert [i.get("document") for i in items(event, user)] == ["notice"]


def test_the_most_urgent_comes_first_and_waiting_comes_last(event, user, today):
    issue = issues.start(user, event, Issue.Kind.QUESTION)
    sending.mark_sent(user, event.project, kind="rfi", title="RFI 12", sent_on=today, event=event)
    issue.refresh_from_db()
    services.add_deadline(user, event, action="Send the pumping records", start_date=today, period_days=3)
    services.add_deadline(user, event, action="Return the pumps", start_date=today, period_days=60)
    assert [i["title"] for i in items(event, user)] == ["Send the pumping records", "Return the pumps", "Waiting for an answer"]


def test_a_settled_event_offers_to_close_and_can_be_reopened(event, user):
    issue = issues.start(user, event, Issue.Kind.NOTICE)
    issues.settle(user, issue, "no_claim_needed")
    found = whats_next.for_event(event, user)
    assert [i["kind"] for i in found["items"]] == ["close"] and found["settled"][0]["label"] == "No claim needed"
    api_client(user).post(f"/api/projects/{event.project_id}/issues/{issue.pk}/reopen/")
    assert items(event, user)[0]["document"] == "notice"


def test_a_late_notice_says_what_that_can_cost_and_to_send_it_anyway(event, user, today):
    issue = issues.start(user, event, Issue.Kind.NOTICE)
    issues.confirm_aware(user, issue, today - timedelta(days=40))
    [notice] = items(event, user)
    assert notice["due_date"] == today - timedelta(days=12)
    assert "can cost you the claim" in notice["text"] and "Send it now" in notice["text"]


def test_a_typed_period_isnt_credited_to_the_contract(event, project, user):
    ContractDate.objects.filter(project=project, rule="notice").update(entered_by_hand=True, period_days=7)
    issues.start(user, event, Issue.Kind.NOTICE)
    first = items(event, user)[0]
    assert first["why"]["entered_by"] == (user.display_name or user.username)
    assert first["text"].startswith("The time for giving notice has passed")  # Seven days, ten days ago.
