"""What a claim won is kept, and its money is asked for in the next monthly statement."""
from datetime import date
from decimal import Decimal

import pytest

from conftest import api_client
from projects.models import ProjectMembership
from records import services
from records.models import Deadline
from tracking import payments, sending, whats_next
from tracking.models import ContractDate, Issue, Payment


@pytest.fixture
def claimed(project, user):
    """A claim sent in October, waiting for the Engineer's reply."""
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    ContractDate.objects.create(project=project, rule="engineer_reply", state="period", period_days=42, counted_from="claim_received", confirmed_by=user)
    event = services.create_event(user, project, title="Gate 4 detour")
    sending.mark_sent(user, project, kind="notice", title="Notice", sent_on=date(2026, 9, 25), event=event)
    from tracking import milestones

    milestones.add(user, event, "effects_ended", date(2026, 10, 1))
    sending.mark_sent(user, project, kind="claim", title="Claim", sent_on=date(2026, 10, 30), event=event)
    return Issue.objects.get(event=event)


def act(user, issue, action, **body):
    response = api_client(user).post(f"/api/projects/{issue.project_id}/issues/{issue.pk}/{action}/", body, format="json")
    issue.refresh_from_db()
    return response


def month(issue, first):
    return Payment.objects.create(project=issue.project, month=first)


def asked(payment, user):
    return [s for s in whats_next.for_payment(payment, user)["items"] if s["kind"] == "agreed"]


def test_agreed_money_goes_in_the_next_statement_due_and_only_there(claimed, user):
    november, december = month(claimed, date(2026, 11, 1)), month(claimed, date(2026, 12, 1))
    assert act(user, claimed, "settle", outcome="claim_agreed", agreed_days=6, agreed_amount="145000").status_code == 200
    [step] = asked(november, user)
    assert step["title"] == "Include the AED 145,000 agreed for “Gate 4 detour”" and asked(december, user) == []
    payments.record_statement(user, november, date(2026, 12, 5))  # Sent without it, so it moves on.
    assert asked(november, user) == [] and len(asked(december, user)) == 1


def test_saying_its_in_the_statement_settles_it_and_can_be_undone(claimed, user):
    december = month(claimed, date(2026, 12, 1))
    act(user, claimed, "settle", outcome="claim_agreed", agreed_amount="145000")
    url = f"/api/projects/{claimed.project_id}/payments/{december.pk}/agreed/"
    api_client(user).post(url, {"issue_id": str(claimed.pk), "included": True}, format="json")
    assert asked(december, user) == []
    [settled] = whats_next.for_event(claimed.event, user)["settled"]
    assert settled["agreed"]["words"] == "AED 145,000" and settled["agreed"]["asked_for_in"]["month"] == "December"
    api_client(user).post(url, {"issue_id": str(claimed.pk), "included": False}, format="json")
    assert len(asked(december, user)) == 1


def test_only_time_agreed_asks_for_nothing(claimed, user):
    december = month(claimed, date(2026, 12, 1))
    act(user, claimed, "settle", outcome="claim_agreed", agreed_days=1)
    assert asked(december, user) == []
    assert whats_next.for_event(claimed.event, user)["settled"][0]["agreed"]["words"] == "1 day"


def test_part_agreed_keeps_the_rest_open_and_asks_for_the_part(claimed, user):
    december = month(claimed, date(2026, 12, 1))
    act(user, claimed, "dispute", on_date="2026-12-10", agreed_days=6, agreed_amount="100000")
    step = next(s for s in whats_next.for_event(claimed.event, user)["items"] if s["kind"] == "outcome")
    assert step["title"] == "You dispute the Engineer's decision" and step["holder"] is None and not step["waiting"]
    assert step["text"].startswith("They agreed 6 days and AED 100,000, and you dispute the rest.")
    assert not claimed.deadlines.filter(contract_rule="engineer_reply", status=Deadline.Status.OPEN).exists()  # They did reply.
    assert len(asked(december, user)) == 1


def test_what_was_agreed_can_be_corrected_but_not_nonsense(claimed, user):
    act(user, claimed, "settle", outcome="claim_agreed")
    act(user, claimed, "agreed", agreed_days=4, agreed_amount="99.50")
    assert claimed.agreed_days == 4 and claimed.agreed_amount == Decimal("99.50") and claimed.outcome == "claim_agreed"
    assert act(user, claimed, "agreed", agreed_days="four", agreed_amount=None).status_code == 400
    assert act(user, claimed, "agreed", agreed_days=None, agreed_amount="-1").status_code == 400
    assert claimed.agreed_days == 4
