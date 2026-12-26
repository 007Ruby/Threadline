"""Issues: steps, due dates from confirmed contract dates only, and settling or reopening by hand."""
from datetime import date

import pytest

from audit.models import AuditLog
from conftest import api_client
from projects.models import ProjectMembership
from records import services
from records.models import Deadline
from tracking import issues, sending
from tracking.models import ContractDate, Issue


@pytest.fixture
def event(project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    event = services.create_event(user, project, title="Crane breakdown")
    item = services.create_manual_item(user, project, "TC-1 gearbox failed", "", date(2026, 12, 9))
    services.file_item(user, item, [event])
    return event


def confirm(project, user, rule, days):
    ContractDate.objects.create(project=project, rule=rule, state="period", period_days=days, counted_from="aware", confirmed_by=user)


def url(project, suffix):
    return f"/api/projects/{project.pk}/{suffix}"


def test_a_notice_issue_guesses_awareness_from_the_first_record(event, user):
    issue = issues.start(user, event, Issue.Kind.NOTICE)
    assert issue.aware_on == date(2026, 12, 9) and not issue.aware_confirmed
    assert issues.data(issue)["stage"] == "notice"


def test_a_confirmed_period_gives_its_due_date(event, project, user):
    confirm(project, user, "notice", 14)
    issue = issues.start(user, event, Issue.Kind.NOTICE)
    assert issue.deadlines.get(contract_rule="notice").due_date == date(2026, 12, 23)


def test_no_confirmed_period_gives_no_date_and_asks_once(event, project, user):
    issue = issues.start(user, event, Issue.Kind.NOTICE)
    assert not issue.deadlines.exists() and issues.data(issue)["rule_needed"] == "notice"
    # Someone says the contract is silent. There's still no date, and it isn't asked again.
    ContractDate.objects.create(project=project, rule="notice", state="not_found", confirmed_by=user)
    assert not issue.deadlines.exists() and issues.data(issue)["rule_needed"] is None


def test_confirming_the_rule_later_adds_the_waiting_date(event, project, user):
    issue = issues.start(user, event, Issue.Kind.NOTICE)
    ContractDate.objects.create(project=project, rule="notice", suggested={"state": "period", "period_days": 28, "counted_from": "aware"})
    api_client(user).post(url(project, "contract-dates/notice/agree/"))
    assert issue.deadlines.get(contract_rule="notice").due_date == date(2027, 1, 6)


def test_changing_awareness_moves_the_due_date(event, project, user):
    confirm(project, user, "notice", 28)
    issue = issues.start(user, event, Issue.Kind.NOTICE)
    api_client(user).post(url(project, f"issues/{issue.pk}/aware/"), {"on_date": "2026-12-11"}, format="json")
    assert issue.deadlines.get(contract_rule="notice").due_date == date(2027, 1, 8)
    assert event.milestones.get(kind="became_aware").on_date == date(2026, 12, 11)


def test_marking_the_notice_sent_asks_about_claiming(event, project, user):
    confirm(project, user, "notice", 28)
    issue = issues.start(user, event, Issue.Kind.NOTICE)
    api_client(user).post(url(project, f"events/{event.pk}/sent/"), {"kind": "notice", "title": "Notice", "sent_on": "2026-12-16"}, format="json")
    issue.refresh_from_db()
    data = issues.data(issue)
    assert data["stage"] == "want_claim" and data["next_step"] == "Do you want to claim?"
    assert issue.deadlines.get(contract_rule="notice").status == "done"


def test_no_claim_needed_stops_tracking_and_can_be_reopened(event, project, user):
    confirm(project, user, "detailed_claim", 84)
    issue = issues.start(user, event, Issue.Kind.NOTICE)
    client = api_client(user)
    client.post(url(project, f"events/{event.pk}/sent/"), {"kind": "notice", "title": "Notice", "sent_on": "2026-12-16"}, format="json")
    data = client.post(url(project, f"issues/{issue.pk}/claim/"), {"wants_claim": False}, format="json").json()
    assert data["stage"] == "settled" and data["outcome"] == "no_claim_needed" and data["settled_by"] == user.username
    assert issue.deadlines.get(contract_rule="detailed_claim").status == "not_applicable"
    assert client.get(url(project, f"events/{event.pk}/issues/")).json()["all_settled"] is True
    data = client.post(url(project, f"issues/{issue.pk}/reopen/")).json()
    assert data["stage"] == "want_claim"
    assert issue.deadlines.get(contract_rule="detailed_claim").status == "open"
    assert AuditLog.objects.filter(action="issue.reopened").exists()


def test_writing_a_notice_starts_its_issue(event, project, user, monkeypatch):
    monkeypatch.setattr("drafting.services._start_writing", lambda draft: None)
    api_client(user).post(url(project, f"events/{event.pk}/drafts/"), {"kind": "notice"}, format="json")
    assert Issue.objects.filter(event=event, kind="notice").count() == 1


def test_a_question_waits_for_its_answer(event, project, user):
    confirm(project, user, "rfi_reply", 7)
    client = api_client(user)
    client.post(url(project, f"events/{event.pk}/sent/"), {"kind": "rfi", "title": "RFI 12", "sent_on": "2026-12-16"}, format="json")
    issue = Issue.objects.get(kind="question")
    assert issue.deadlines.get(contract_rule="rfi_reply").due_date == date(2026, 12, 23)
    data = client.post(url(project, f"issues/{issue.pk}/answer/"), {"on_date": "2026-12-20"}, format="json").json()
    assert data["outcome"] == "answered" and event.milestones.filter(kind="rfi_answered").exists()


def test_a_disputed_rejection_stays_open(event, project, user):
    sending.mark_sent(user, project, kind="claim", title="Claim", sent_on=date(2026, 12, 1), event=event)
    issue = issues.start(user, event, Issue.Kind.NOTICE)
    data = api_client(user).post(url(project, f"issues/{issue.pk}/dispute/"), {"on_date": "2026-12-30"}, format="json").json()
    assert data["outcome"] is None and data["rejection_disputed"] is True


def test_ignoring_never_closes(event, user):
    issue = issues.start(user, event, Issue.Kind.NOTICE)
    issues.ensure_due_dates(issue)
    issue.refresh_from_db()
    assert not issue.settled and Deadline.objects.filter(status="not_applicable").count() == 0
