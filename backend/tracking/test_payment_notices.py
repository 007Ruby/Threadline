"""Where the serious notices live: on a payment, never on an event."""
from datetime import date

import pytest

from conftest import api_client
from projects.models import ProjectMembership
from records import services
from tracking.models import ContractDate, Issue, Payment


@pytest.fixture
def payment(project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    for rule, days in (("suspension_notice", 21), ("termination_notice", 14)):
        ContractDate.objects.create(project=project, rule=rule, state="period", period_days=days, counted_from="notice_sent", confirmed_by=user)
    return Payment.objects.create(project=project, month=date(2026, 9, 1))


def send(user, payment, kind, received="2026-12-02"):
    return api_client(user).post(f"/api/projects/{payment.project_id}/payments/{payment.pk}/sent/",
                                 {"kind": kind, "title": kind, "sent_on": "2026-12-01", "received_on": received}, format="json")


@pytest.mark.parametrize("kind", ["suspension", "termination"])
def test_an_event_has_neither(payment, user, kind):
    event = services.create_event(user, payment.project, title="Crane breakdown")
    base = f"/api/projects/{payment.project_id}/events/{event.pk}/"
    client = api_client(user)
    assert client.post(base + "drafts/", {"kind": kind, "reason": "late_payment"}, format="json").status_code == 400
    assert client.post(base + "sent/", {"kind": kind, "title": "x", "sent_on": "2026-12-01"}, format="json").status_code == 400
    assert client.post(base + "milestones/", {"kind": "work_suspended", "on_date": "2026-12-01"}, format="json").status_code == 400


def test_termination_is_only_for_late_payment(payment, user):
    url = f"/api/projects/{payment.project_id}/payments/{payment.pk}/drafts/"
    assert api_client(user).post(url, {"kind": "termination", "reason": "prolonged_suspension"}, format="json").status_code == 400


def test_the_payment_shows_its_countdown_and_its_trail(payment, user):
    send(user, payment, "suspension")
    data = api_client(user).get(f"/api/projects/{payment.project_id}/payments/{payment.pk}/").json()
    assert next(e for e in data["next"] if e["kind"] == "fixed")["title"].startswith("Notice of suspension")
    assert [row["title"] for row in data["timeline"] if row["kind"] == "sent"] == ["suspension"]


def test_a_notice_on_a_payment_starts_no_claim(payment, user, monkeypatch):
    monkeypatch.setattr("drafting.services._start_writing", lambda draft: None)
    data = api_client(user).post(f"/api/projects/{payment.project_id}/payments/{payment.pk}/drafts/", {"kind": "notice"}, format="json").json()
    assert data["event"]["payment_id"] == str(payment.pk) and not Issue.objects.exists()


def test_work_suspended_is_recorded_on_the_payment(payment, user):
    url = f"/api/projects/{payment.project_id}/payments/{payment.pk}/milestones/"
    assert api_client(user).post(url, {"kind": "work_suspended", "on_date": "2026-12-28"}, format="json").status_code == 201


def test_only_the_person_who_started_one_sees_it_next(payment, user, colleague, monkeypatch):
    monkeypatch.setattr("drafting.services._start_writing", lambda draft: None)
    ProjectMembership.objects.create(project=payment.project, user=colleague, role="member")
    base = f"/api/projects/{payment.project_id}/payments/{payment.pk}/"
    api_client(user).post(base + "drafts/", {"kind": "suspension", "reason": "late_payment"}, format="json")
    kinds = lambda person: [e.get("document") for e in api_client(person).get(base).json()["next"]]  # noqa: E731
    assert "suspension" in kinds(user) and "suspension" not in kinds(colleague)
    assert api_client(colleague).get(base + "published/").json() == []
