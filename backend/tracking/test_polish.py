"""Fixes from the browser check: no due date for a step already sent, and steps that follow what was sent."""
from datetime import timedelta

import pytest
from django.utils import timezone

from projects.models import ProjectMembership
from records import services
from tracking import issues, milestones, sending, suggestions, whats_next
from tracking.models import ContractDate, Issue, SentRecord


@pytest.fixture
def issue(project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    for rule, days, start in (("notice", 28, "aware"), ("detailed_claim", 42, "aware"), ("interim_claims", 30, "previous_claim"), ("final_claim", 28, "effects_ended")):
        ContractDate.objects.create(project=project, rule=rule, state="period", period_days=days, counted_from=start, confirmed_by=user)
    event = services.create_event(user, project, title="Hoarding damage")
    today = timezone.localdate()
    found = Issue.objects.create(project=project, event=event, kind="notice", started_by=user, wants_claim=True, aware_on=today - timedelta(days=90))
    found.notice = SentRecord.objects.create(project=project, event=event, kind="notice", title="Notice", sent_on=today - timedelta(days=80), marked_by=user)
    found.detailed_claim = SentRecord.objects.create(project=project, event=event, kind="claim", title="Claim", sent_on=today - timedelta(days=40), marked_by=user)
    found.save()
    issues.ensure_due_dates(found, user)
    return found


def test_no_due_date_for_a_step_already_sent(issue):
    assert not issue.deadlines.filter(contract_rule__in=["notice", "detailed_claim"]).exists()


def _subjects(event, user):
    return [entry.get("subject") for entry in whats_next.for_event(event, user)["items"]]


def test_interim_claims_stop_when_the_effects_end(issue, user):
    assert "Next interim claim" in _subjects(issue.event, user)
    milestones.add(user, issue.event, "effects_ended", timezone.localdate())
    assert "Next interim claim" not in _subjects(issue.event, user) and "Final claim" in _subjects(issue.event, user)


def test_a_sent_interim_claim_moves_the_date_on(issue, user):
    before = next(e for e in whats_next.for_event(issue.event, user)["items"] if e.get("subject") == "Next interim claim")
    sending.mark_sent(user, issue.project, kind="interim_claim", title="Interim 1", sent_on=timezone.localdate(), event=issue.event)
    after = next(e for e in whats_next.for_event(issue.event, user)["items"] if e.get("subject") == "Next interim claim")
    assert after["due_date"] > before["due_date"]


def test_only_deadline_cards_show_a_due_date(issue, user):
    card = suggestions.propose(issue.event, "settled_check", sources=[], issue=issue, reason="Agreed.")
    assert suggestions.card(card, user)["due_date"] is None
