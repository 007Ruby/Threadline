"""In dispute is a state: it starts after a rejection, ends when someone says how, and nothing inside it is followed."""
from datetime import date, timedelta

import pytest
from django.utils import timezone

from conftest import api_client
from projects.models import ProjectMembership
from records import services
from records.models import Deadline
from tracking import disputes, issues, milestones, sending
from tracking.models import ContractDate, Issue

REJECTED, DISPUTED = date(2026, 11, 20), date(2026, 11, 25)


@pytest.fixture
def claimed(project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    event = services.create_event(user, project, title="Rooftop plant move: claim")
    milestones.add(user, event, "effects_ended", date(2026, 10, 1))
    sending.mark_sent(user, project, kind="notice", title="Notice", sent_on=date(2026, 9, 25), event=event)
    sending.mark_sent(user, project, kind="claim", title="Claim", sent_on=date(2026, 10, 30), event=event)
    return Issue.objects.get(event=event)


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
    act(user, claimed, "reject", on_date=str(REJECTED))
    assert disputes.stage(claimed) == "rejected" and not claimed.rejection_disputed and open_due(claimed) == []
    act(user, claimed, "dispute", on_date=str(DISPUTED), note="With our lawyers.")
    assert disputes.stage(claimed) == "in_dispute" and disputes.dates(claimed) == {"rejected": REJECTED, "in_dispute": DISPUTED}
    assert claimed.dispute_note == "With our lawyers."
    act(user, claimed, "undispute")
    assert disputes.stage(claimed) == "rejected" and claimed.dispute_note == ""


def test_the_last_day_to_challenge_is_the_only_date_kept(claimed, user):
    period(claimed, "dispute_raise", 28, "claim_rejected")
    act(user, claimed, "reject", on_date=str(REJECTED))
    assert open_due(claimed) == [("dispute_raise", REJECTED + timedelta(days=28))]
    act(user, claimed, "dispute", on_date=str(DISPUTED))
    assert open_due(claimed) == []
    act(user, claimed, "undispute")
    assert open_due(claimed) == [("dispute_raise", REJECTED + timedelta(days=28))]


def test_no_date_is_made_up_when_the_contract_sets_none(claimed, user):
    act(user, claimed, "reject", on_date=str(REJECTED))
    assert open_due(claimed) == []


def test_correcting_or_undoing_the_trail_moves_the_state(claimed, user):
    act(user, claimed, "dispute", on_date=str(DISPUTED), rejected_on=str(REJECTED))
    milestones.undo(user, milestones.current(claimed.event, "in_dispute"))
    claimed.refresh_from_db()
    assert disputes.stage(claimed) == "rejected"
    act(user, claimed, "dispute", on_date=str(DISPUTED))
    milestones.undo(user, milestones.current(claimed.event, "claim_rejected"))
    claimed.refresh_from_db()
    assert disputes.stage(claimed) is None and not claimed.rejection_disputed


def test_a_dispute_cant_start_before_the_rejection_or_the_claim(claimed, user, project):
    act(user, claimed, "reject", on_date=str(REJECTED))
    assert act(user, claimed, "dispute", on_date=str(REJECTED - timedelta(days=1))).status_code == 400
    assert act(user, claimed, "undispute").status_code == 400
    bare = issues.start(user, services.create_event(user, project, title="Gate shut"), Issue.Kind.NOTICE)
    assert act(user, bare, "dispute").status_code == 400


@pytest.mark.parametrize("outcome", ["dispute_settled", "dispute_won", "dispute_lost", "dispute_dropped"])
def test_someone_says_how_it_ended(claimed, user, outcome):
    act(user, claimed, "dispute", on_date=str(DISPUTED), rejected_on=str(REJECTED))
    act(user, claimed, "settle", outcome=outcome)
    assert claimed.settled and disputes.stage(claimed) is None
    act(user, claimed, "reopen")
    assert disputes.stage(claimed) == "in_dispute"


def test_what_was_won_is_asked_for(claimed, user):
    from tracking import payments
    from tracking.models import Payment

    month = Payment.objects.create(project=claimed.project, month=date(2026, 12, 1))
    act(user, claimed, "dispute", on_date=str(DISPUTED), rejected_on=str(REJECTED))
    act(user, claimed, "settle", outcome="dispute_won", agreed_days=9, agreed_amount="90000")
    assert payments.agreed_to_ask_for(month) == [claimed]


def test_the_events_list_says_in_dispute(claimed, user):
    act(user, claimed, "dispute", on_date=str(DISPUTED), rejected_on=str(REJECTED))
    [row] = api_client(user).get(f"/api/projects/{claimed.project_id}/events/").json()
    assert row["where"] == "In dispute"
    act(user, claimed, "settle", outcome="dispute_dropped", on_date=str(timezone.localdate()))
    assert api_client(user).get(f"/api/projects/{claimed.project_id}/events/").json()[0]["where"] == ""
