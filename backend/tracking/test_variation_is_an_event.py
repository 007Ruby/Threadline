"""A variation is one event from start to finish: its notice, claim and price are on the same trail."""
from datetime import date

import pytest

from assistant.context import ContextBuilder
from conftest import api_client
from core.ai import FakeProvider
from projects.models import ProjectMembership
from records import services
from records.models import Event
from tracking import issues, sending, variations, whats_next
from tracking.models import ContractDate, Issue, Variation

TOLD = date(2026, 12, 14)


@pytest.fixture
def event(project, user, colleague):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    ProjectMembership.objects.create(project=project, user=colleague, role="member")
    event = services.create_event(user, project, title="EI-044 podium waterproofing", description="A new membrane.", type="information_delay")
    services.file_item(user, services.create_manual_item(user, project, "EI-044", "", TOLD), [event])
    return event


def kinds(event, user):
    event.refresh_from_db()
    return [step["kind"] for step in whats_next.for_event(event, user)["items"]]


def test_one_that_reads_like_a_change_is_asked_about_and_keeps_everything(event, user, colleague):
    assert "is_variation" in kinds(event, user) and "is_variation" not in kinds(event, colleague)
    issue = issues.start(user, event, Issue.Kind.NOTICE)
    services.update_event(user, event, type="variation")
    variation = variations.of(event)
    assert variation.reference == "EI-044" and variation.instructed_on == TOLD
    assert "is_variation" not in kinds(event, user) and variations.notice(variation) == issue
    assert event.item_links.count() == 1 and Event.objects.count() == 1


def test_changing_the_type_back_and_forth_loses_nothing(event, user):
    services.update_event(user, event, type="variation")
    variations.record_price(user, variations.of(event), TOLD, "90000", 6)
    services.update_event(user, event, type="site_conditions")
    assert variations.of(event) is None and "reply" not in kinds(event, user)
    services.update_event(user, event, type="variation")
    assert variations.of(event).asked_days == 6 and "reply" in kinds(event, user) and Variation.objects.count() == 1


def test_a_disagreement_is_claimed_on_the_same_event(event, user):
    services.update_event(user, event, type="variation")
    variation = variations.of(event)
    sending.mark_sent(user, event.project, kind="notice", title="Notice: EI-044", sent_on=TOLD, event=event)
    assert "want_claim" in kinds(event, user)
    variations.record_price(user, variation, TOLD, "90000", 6)
    variations.record_answer(user, variation, "less", date(2026, 12, 20), "50000", 0)
    assert "difference" in kinds(event, user) and "want_claim" not in kinds(event, user)  # "What now?" asks that too.
    variations.claim(user, variation)
    found = whats_next.for_event(event, user)["items"]
    assert [s["document"] for s in found if s["kind"] == "write"] == ["claim"] and Event.objects.count() == 1


def test_agreeing_settles_the_notice_and_taking_it_back_opens_it(event, user):
    services.update_event(user, event, type="variation")
    variation = variations.of(event)
    sending.mark_sent(user, event.project, kind="notice", title="Notice: EI-044", sent_on=TOLD, event=event)
    variations.record_price(user, variation, TOLD, "", 6)
    variations.record_answer(user, variation, "agreed", date(2026, 12, 20))
    assert variations.notice(variation).outcome == "no_claim_needed" and "close" in kinds(event, user)
    variations.clear_answer(user, variation)
    assert variations.notice(variation).outcome == "" and "close" not in kinds(event, user)


def test_accepting_less_settles_it_too(event, user):
    services.update_event(user, event, type="variation")
    variation = variations.of(event)
    issues.start(user, event, Issue.Kind.NOTICE)
    variations.record_answer(user, variation, "less", date(2026, 12, 20))
    variations.accept_rest(user, variation, True)
    assert variations.notice(variation).settled
    variations.accept_rest(user, variation, False)
    assert not variations.notice(variation).settled


def test_it_is_in_the_calendar_and_the_chatbots_context(event, user, project):
    ContractDate.objects.create(project=project, rule="variation_price", state="period", period_days=14, counted_from="instructed", confirmed_by=user)
    services.update_event(user, event, type="variation")
    days = api_client(user).get(f"/api/projects/{project.pk}/calendar/?month=2026-12").json()
    [entry] = [e for e in days["2026-12-28"]["entries"] if e["kind"] == "due"]
    assert entry["label"] == "Due: EI-044 podium waterproofing: send your price" and entry["event_id"] == str(event.pk) and entry["why"]["days"] == 14
    text = ContextBuilder(project, user, FakeProvider()).build("What does EI-044 cost?").text
    assert "(Variation, open, 1 records)" in text and "Price not sent." in text and "price due 2026-12-28" in text
