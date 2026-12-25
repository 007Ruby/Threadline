"""Interim and final claims: effects continuing, effects ended, and the claim each stage writes."""
from datetime import date

import pytest

from conftest import api_client
from projects.models import ProjectMembership
from records import services
from records.models import AISuggestion
from tracking import issues, suggestions
from tracking.checks import run_checks
from tracking.models import ContractDate, Issue


@pytest.fixture
def issue(project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    for rule, days, start in (("interim_claims", 30, "previous_claim"), ("final_claim", 28, "effects_ended"), ("engineer_reply", 42, "claim_received")):
        ContractDate.objects.create(project=project, rule=rule, state="period", period_days=days, counted_from=start, confirmed_by=user)
    event = services.create_event(user, project, title="Crane breakdown")
    item = services.create_manual_item(user, project, "TC-1 gearbox failed", "", date(2026, 12, 9))
    services.file_item(user, item, [event])
    issue = issues.start(user, event, Issue.Kind.NOTICE)
    client = api_client(user)
    for kind, day in (("notice", "2026-12-16"), ("claim", "2027-01-20")):
        client.post(f"/api/projects/{project.pk}/events/{event.pk}/sent/", {"kind": kind, "title": kind, "sent_on": day}, format="json")
    issue.refresh_from_db()
    return issue


def post(user, issue, suffix, body):
    return api_client(user).post(f"/api/projects/{issue.project_id}/{suffix}", body, format="json")


def test_while_effects_continue_interim_claims_are_due(issue):
    assert issues.stage(issue) == "interim"
    assert issue.deadlines.get(contract_rule="interim_claims", status="open").due_date == date(2027, 2, 19)


def test_each_interim_claim_brings_the_next(issue, user):
    post(user, issue, f"events/{issue.event_id}/sent/", {"kind": "interim_claim", "title": "Interim 1", "sent_on": "2027-02-18"})
    open_dates = list(issue.deadlines.filter(contract_rule="interim_claims", status="open").values_list("due_date", flat=True))
    assert open_dates == [date(2027, 3, 20)]


def test_a_repaired_crane_records_effects_ended_and_suggests_the_final_claim(issue, user, project):
    repaired = services.create_manual_item(user, project, "TC-1 back in service", "Crane repaired and working.", date(2027, 3, 3))
    services.file_item(user, repaired, [issue.event])
    card = suggestions.propose(issue.event, "effects_ended", sources=[{"item_id": str(repaired.pk), "quote": "Crane repaired"}],
                               ai_values={"ended_on": "2027-03-03"}, reason="The crane is repaired.")
    assert suggestions.card(card, user)["edits"][0]["key"] == "ended_on"  # It asks for the end date.
    post(user, issue, f"suggestions/{card.pk}/accept/", {})
    issue.refresh_from_db()
    assert issue.event.milestones.get(kind="effects_ended").on_date == date(2027, 3, 3)
    assert issues.stage(issue) == "final_claim" and not issue.settled
    assert issue.deadlines.get(contract_rule="final_claim").due_date == date(2027, 3, 31)
    run_checks(project)
    assert AISuggestion.objects.filter(type="final_claim_due", issue=issue, status="pending").exists()


def test_correcting_the_end_date_moves_the_final_claim(issue, user):
    post(user, issue, f"events/{issue.event_id}/milestones/", {"kind": "effects_ended", "on_date": "2027-03-03"})
    milestone = issue.event.milestones.get(kind="effects_ended")
    api_client(user).patch(f"/api/projects/{issue.project_id}/milestones/{milestone.pk}/", {"on_date": "2027-03-10"}, format="json")
    assert issue.deadlines.get(contract_rule="final_claim").due_date == date(2027, 4, 7)


def test_the_final_claim_leads_to_the_reply(issue, user):
    post(user, issue, f"events/{issue.event_id}/milestones/", {"kind": "effects_ended", "on_date": "2027-03-03"})
    post(user, issue, f"events/{issue.event_id}/sent/", {"kind": "final_claim", "title": "Final", "sent_on": "2027-03-25"})
    issue.refresh_from_db()
    assert issues.stage(issue) == "reply" and issue.deadlines.get(contract_rule="final_claim").status == "done"


def test_a_claim_written_mid_way_is_an_interim_claim(issue, user, monkeypatch):
    monkeypatch.setattr("drafting.services._start_writing", lambda draft: None)
    data = post(user, issue, f"events/{issue.event_id}/drafts/", {"kind": "claim"}).json()
    from drafting.models import Draft

    assert Draft.objects.get(pk=data["id"]).claim_stage == "interim"
