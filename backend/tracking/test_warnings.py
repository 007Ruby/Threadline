"""Notices of suspension and termination: on payments only, buttons only, a countdown, and fixed rather than replied."""
from datetime import date

import pytest
from django.utils import timezone

from conftest import api_client
from projects.models import ProjectMembership
from records import services
from tracking import issues
from tracking.models import ContractDate, Issue, Payment
from tracking.suggest_ai import AI_TYPES


@pytest.fixture
def payment(project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    for rule, days in (("suspension_notice", 21), ("termination_notice", 14)):
        ContractDate.objects.create(project=project, rule=rule, state="period", period_days=days, counted_from="notice_sent", confirmed_by=user)
    return Payment.objects.create(project=project, month=date(2026, 9, 1))


def send(user, payment, kind, received="2026-12-02"):
    return api_client(user).post(f"/api/projects/{payment.project_id}/payments/{payment.pk}/sent/",
                                 {"kind": kind, "title": kind, "sent_on": "2026-12-01", "received_on": received}, format="json")


def test_the_ai_never_suggests_suspension_or_termination():
    assert not [key for key in AI_TYPES if "suspen" in key or "termin" in key]


def test_writing_needs_a_reason_from_the_list(payment, user, monkeypatch):
    monkeypatch.setattr("drafting.services._start_writing", lambda draft: None)
    client = api_client(user)
    url = f"/api/projects/{payment.project_id}/payments/{payment.pk}/drafts/"
    assert client.post(url, {"kind": "suspension", "reason": "we are cross"}, format="json").status_code == 400
    assert client.post(url, {"kind": "suspension", "reason": "late_payment"}, format="json").status_code == 201
    assert Issue.objects.get(event=payment.file).reason == "late_payment"


def test_the_countdown_runs_from_when_they_received_it(payment, user):
    send(user, payment, "suspension")
    issue = Issue.objects.get(kind="suspension")
    assert issues.countdown_end(issue) == date(2026, 12, 23) and issues.stage(issue) in ("countdown", "check")


def test_a_reply_is_not_a_fix_and_the_end_asks_has_it_been_fixed(payment, user, monkeypatch):
    send(user, payment, "suspension")
    issue = Issue.objects.get(kind="suspension")
    monkeypatch.setattr(timezone, "localdate", lambda: date(2026, 12, 10))
    reply = services.create_manual_item(user, payment.project, "We'll pay soon", "We will pay soon.", date(2026, 12, 9))
    services.file_item(user, reply, [payment.file])
    assert issues.stage(issue) == "countdown"  # Still running: a reply changes nothing.
    monkeypatch.setattr(timezone, "localdate", lambda: date(2026, 12, 24))
    assert issues.data(issue)["next_step"] == "The notice period has ended. Has this been fixed?"


def test_termination_never_says_you_can_terminate(payment, user, monkeypatch):
    send(user, payment, "termination")
    issue = Issue.objects.get(kind="termination")
    monkeypatch.setattr(timezone, "localdate", lambda: date(2026, 12, 20))
    data = api_client(user).post(f"/api/projects/{payment.project_id}/issues/{issue.pk}/not-fixed/").json()
    assert data["next_step"] == "The notice period has ended. Legal advice recommended before the next step."
    assert "you can terminate" not in data["next_step"].lower()


def test_suspension_not_fixed_says_you_may_be_able_to_suspend(payment, user, monkeypatch):
    send(user, payment, "suspension")
    issue = Issue.objects.get(kind="suspension")
    issues.not_fixed(user, issue)
    assert issues.data(issue)["next_step"] == "You may now be able to suspend work. Legal advice recommended."


def test_fixed_settles_it(payment, user):
    send(user, payment, "suspension")
    issue = Issue.objects.get(kind="suspension")
    data = api_client(user).post(f"/api/projects/{payment.project_id}/issues/{issue.pk}/fixed/").json()
    assert data["outcome"] == "fixed"
