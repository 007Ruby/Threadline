"""Refused work is claimed in an event of its own, with a link both ways."""
from datetime import date

import pytest

from conftest import api_client
from projects.models import ProjectMembership
from records import services
from records.models import Event
from tracking import payments, whats_next
from tracking.models import ContractDate, Issue, Payment


@pytest.fixture
def october(project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    ContractDate.objects.create(project=project, rule="notice", state="period", period_days=28, counted_from="aware", confirmed_by=user)
    payment = Payment.objects.create(project=project, month=date(2026, 10, 1))
    payments.record_statement(user, payment, date(2026, 11, 14), "500000")
    letter = services.create_manual_item(user, project, "Statement breakdown", "", date(2026, 11, 14))
    services.file_item(user, letter, [payment.file])
    payments.record_ipc(user, payment, date(2026, 12, 12), "400000", [{"kind": "refused", "amount": "100000"}])
    return payment


def claim(user, payment):
    line = payment.lines.get()
    body = {"line_id": str(line.pk), "decision": "event"}
    return api_client(user).post(f"/api/projects/{payment.project_id}/payments/{payment.pk}/refused/", body, format="json").json()


def test_claiming_opens_an_event_whose_next_step_is_the_notice(user, october):
    event = Event.objects.get(pk=claim(user, october)["event_id"])
    issue = event.issues.get()
    assert issue.kind == Issue.Kind.NOTICE and issue.aware_on == date(2026, 12, 12) and not issue.aware_confirmed
    steps = whats_next.for_event(event, user)["items"]
    notice = next(s for s in steps if s["kind"] == "write")
    assert notice["document"] == "notice" and notice["due_date"] == date(2027, 1, 9)
    assert "certified less than you asked for" in next(s for s in steps if s["kind"] == "aware")["text"]


def test_the_event_and_the_payment_link_to_each_other(user, october):
    data = claim(user, october)
    event = api_client(user).get(f"/api/projects/{october.project_id}/events/{data['event_id']}/").json()
    assert event["came_from"] == {"kind": "payment", "title": "October 2026 payment", "link": f"/payments?payment={october.pk}"}
    assert data["event_title"] == event["title"] and [row["title"] for row in event["timeline"]] == ["Statement breakdown"]


def test_an_event_that_started_on_its_own_came_from_nowhere(user, october):
    event = services.create_event(user, october.project, title="Crane breakdown")
    assert api_client(user).get(f"/api/projects/{october.project_id}/events/{event.pk}/").json()["came_from"] is None


def test_moving_the_claim_to_the_bin_asks_again(user, october):
    event = Event.objects.get(pk=claim(user, october)["event_id"])
    october.refresh_from_db()
    assert payments.refused_amount(october) == 0
    services.bin_event(user, event)
    october.refresh_from_db()
    assert payments.refused_amount(october) == 100000 and payments.data(october)["event_id"] is None
    assert any(s["kind"] == "refused" for s in whats_next.for_payment(october, user)["items"])
    again = claim(user, october)
    assert again["event_id"] and again["event_id"] != str(event.pk)
