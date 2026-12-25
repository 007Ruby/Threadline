"""Fixes from the browser check: no due date for a step already sent, and cards that follow their due date."""
from datetime import date, timedelta

import pytest
from django.utils import timezone

from projects.models import ProjectMembership
from records import services
from records.models import AISuggestion
from tracking import issues, milestones, suggestions
from tracking.checks import run_checks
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


def test_an_interim_card_closes_when_the_effects_end(issue, user, project):
    run_checks(project)
    card = AISuggestion.objects.get(type="interim_claim_due")
    milestones.add(user, issue.event, "effects_ended", timezone.localdate())
    run_checks(project)
    card.refresh_from_db()
    assert card.status == "rejected" and card.dismiss_reason == "resolved"


def test_the_next_interim_claim_gets_its_own_card(issue, user, project):
    run_checks(project)
    first = AISuggestion.objects.get(type="interim_claim_due")
    suggestions.dismiss(user, first, "already_done", timezone.localdate())  # Records the interim claim as sent.
    issue.refresh_from_db()
    issue.deadlines.filter(contract_rule="interim_claims", status="open").update(start_date=date.today() - timedelta(days=25))
    for deadline in issue.deadlines.filter(contract_rule="interim_claims", status="open"):
        deadline.save()
    run_checks(project)
    assert AISuggestion.objects.filter(type="interim_claim_due", status="pending").exclude(pk=first.pk).exists()


def test_only_deadline_cards_show_a_due_date(issue, user):
    card = suggestions.propose(issue.event, "settled_check", sources=[], issue=issue, reason="Agreed.")
    assert suggestions.card(card, user)["due_date"] is None
