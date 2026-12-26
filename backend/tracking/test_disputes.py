"""A rejected claim can be disputed by the steps this contract sets, and every date follows what's on the trail."""
from datetime import date, timedelta

import pytest
from django.utils import timezone

from conftest import api_client
from projects.models import ProjectMembership
from records import services
from records.models import Deadline
from tracking import disputes, issues, milestones, sending
from tracking.models import ContractDate, DisputeRoute, Issue

REJECTED, RAISED = date(2026, 11, 20), date(2026, 11, 25)


@pytest.fixture
def claimed(project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    event = services.create_event(user, project, title="Rooftop plant move: claim")
    milestones.add(user, event, "effects_ended", date(2026, 10, 1))
    sending.mark_sent(user, project, kind="notice", title="Notice", sent_on=date(2026, 9, 25), event=event)
    sending.mark_sent(user, project, kind="claim", title="Claim", sent_on=date(2026, 10, 30), event=event)
    return Issue.objects.get(event=event)


def route(issue, *steps, decider="", final="arbitration"):
    DisputeRoute.objects.update_or_create(project=issue.project, defaults={"steps": list(steps), "decider": decider, "final": final, "confirmed_by": issue.started_by})


def period(issue, rule, days, start):
    ContractDate.objects.update_or_create(project=issue.project, rule=rule, defaults={"state": "period", "period_days": days, "counted_from": start, "confirmed_by": issue.started_by})


def act(user, issue, action, **body):
    response = api_client(user).post(f"/api/projects/{issue.project_id}/issues/{issue.pk}/{action}/", body, format="json")
    issue.refresh_from_db()
    return response


def open_due(issue):
    return [(d.contract_rule, d.due_date) for d in issue.deadlines.filter(status=Deadline.Status.OPEN).exclude(due_date=None)]


def test_a_rejection_asks_what_now_and_a_dispute_is_a_choice(claimed, user):
    period(claimed, "engineer_reply", 42, "claim_received")
    issues.ensure_due_dates(claimed, user)
    assert open_due(claimed) == [("engineer_reply", date(2026, 12, 11))]
    act(user, claimed, "reject", on_date=str(REJECTED))
    assert disputes.stage(claimed) == "rejected" and not claimed.rejection_disputed and open_due(claimed) == []
    act(user, claimed, "dispute")
    assert disputes.stage(claimed) == "raise" and disputes.dates(claimed)["rejected"] == REJECTED
    act(user, claimed, "undispute")
    assert disputes.stage(claimed) == "rejected"


def test_a_dispute_board_then_talks_then_arbitration(claimed, user):
    route(claimed, "decision", "talks", "final", decider="board")
    period(claimed, "dispute_decision", 84, "dispute_raised")
    period(claimed, "dispute_objection", 28, "dispute_decided")
    period(claimed, "dispute_talks", 56, "dispute_objected")
    act(user, claimed, "dispute", on_date=str(REJECTED))
    act(user, claimed, "dispute-step", step="raised", on_date=str(RAISED))
    assert disputes.stage(claimed) == "decision" and open_due(claimed) == [("dispute_decision", RAISED + timedelta(days=84))]
    act(user, claimed, "dispute-step", step="decided", on_date="2027-01-10")
    assert disputes.stage(claimed) == "object" and open_due(claimed) == [("dispute_objection", date(2027, 2, 7))]
    act(user, claimed, "dispute-step", step="objected", on_date=str(timezone.localdate()))
    assert disputes.stage(claimed) == "talks" and disputes.talks_end(claimed) == timezone.localdate() + timedelta(days=56) and open_due(claimed) == []
    act(user, claimed, "dispute-step", step="final", on_date=str(timezone.localdate()))
    assert disputes.stage(claimed) == "result"


def test_a_contract_with_no_board_goes_from_talks_to_arbitration(claimed, user):
    route(claimed, "notice", "talks", "final")
    period(claimed, "dispute_talks", 30, "dispute_raised")
    act(user, claimed, "dispute", on_date=str(REJECTED))
    today = timezone.localdate()
    act(user, claimed, "dispute-step", step="raised", on_date=str(today - timedelta(days=30)))
    assert disputes.stage(claimed) == "talks"
    act(user, claimed, "dispute-step", step="raised", on_date=str(today - timedelta(days=31)))
    assert disputes.stage(claimed) == "final"  # The time for talks is over.


def test_nothing_is_assumed_until_someone_says_what_the_contract_sets(claimed, user):
    act(user, claimed, "dispute", on_date=str(REJECTED))
    act(user, claimed, "dispute-step", step="raised", on_date=str(RAISED))
    assert disputes.stage(claimed) == "unknown" and open_due(claimed) == []


def test_correcting_or_undoing_a_step_moves_its_dates(claimed, user):
    route(claimed, "decision", decider="engineer")
    period(claimed, "dispute_raise", 28, "claim_rejected")
    period(claimed, "dispute_decision", 42, "dispute_raised")
    act(user, claimed, "dispute", on_date=str(REJECTED))
    assert open_due(claimed) == [("dispute_raise", REJECTED + timedelta(days=28))]
    act(user, claimed, "dispute-step", step="raised", on_date=str(RAISED))
    milestones.correct(user, milestones.current(claimed.event, "dispute_raised"), RAISED + timedelta(days=2))
    assert open_due(claimed) == [("dispute_decision", RAISED + timedelta(days=44))]
    milestones.undo(user, milestones.current(claimed.event, "dispute_raised"))
    assert open_due(claimed) == [("dispute_raise", REJECTED + timedelta(days=28))]
    milestones.undo(user, milestones.current(claimed.event, "claim_rejected"))
    claimed.refresh_from_db()
    assert disputes.stage(claimed) is None and not claimed.rejection_disputed and open_due(claimed) == []


def test_a_period_accepted_later_brings_its_date(claimed, user):
    from tracking import contract_dates

    route(claimed, "decision", decider="board")
    act(user, claimed, "dispute", on_date=str(REJECTED))
    act(user, claimed, "dispute-step", step="raised", on_date=str(RAISED))
    assert open_due(claimed) == []
    contract_dates.edit(user, claimed.project, "dispute_decision", {"state": "period", "period_days": 84, "counted_from": "dispute_raised"})
    assert open_due(claimed) == [("dispute_decision", RAISED + timedelta(days=84))]


def test_steps_are_recorded_in_an_order_that_makes_sense(claimed, user):
    assert act(user, claimed, "dispute-step", step="raised", on_date=str(RAISED)).status_code == 400
    act(user, claimed, "dispute", on_date=str(REJECTED))
    assert act(user, claimed, "dispute-step", step="decided", on_date=str(RAISED)).status_code == 400
    act(user, claimed, "dispute-step", step="raised", on_date=str(RAISED))
    assert act(user, claimed, "dispute-step", step="decided", on_date=str(REJECTED)).status_code == 400
    assert act(user, claimed, "undispute").status_code == 400


def test_how_it_ended_is_kept_and_its_money_is_asked_for(claimed, user):
    from tracking import payments
    from tracking.models import Payment

    month = Payment.objects.create(project=claimed.project, month=date(2026, 12, 1))
    act(user, claimed, "dispute", on_date=str(REJECTED))
    act(user, claimed, "settle", outcome="dispute_ended", agreed_days=9, agreed_amount="90000")
    assert claimed.get_outcome_display() == "Dispute ended" and payments.agreed_to_ask_for(month) == [claimed]
    act(user, claimed, "reopen")
    assert disputes.stage(claimed) == "raise"
