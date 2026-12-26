"""Chasing something you've sent, whether or not the contract gives a time to reply."""
from datetime import timedelta

import pytest
from django.utils import timezone

from conftest import api_client
from projects.models import ProjectMembership
from records import services
from tracking import issues, payments, sending, whats_next
from tracking.models import ContractDate, Issue, Payment


@pytest.fixture
def today():
    return timezone.localdate()


@pytest.fixture
def rfi(project, user, today):
    """An RFI sent 23 days ago, on a contract that sets no time for the answer."""
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    ContractDate.objects.create(project=project, rule="rfi_reply", state="not_found", confirmed_by=user)
    event = services.create_event(user, project, title="Hoarding")
    issues.start(user, event, Issue.Kind.QUESTION)
    return sending.mark_sent(user, project, kind="rfi", title="RFI-29", sent_on=today - timedelta(days=23), event=event)


def step(sent, user):
    return whats_next.for_event(sent.event, user)["items"][0]


def on_today(user, sent):
    rows = api_client(user).get(f"/api/projects/{sent.project_id}/today/").json()["items"]
    return next((row for row in rows if row.get("event", {}).get("id") == str(sent.event_id)), None)


def remind(user, sent, on):
    return api_client(user).patch(f"/api/projects/{sent.project_id}/sent/{sent.pk}/", {"chase_on": str(on) if on else None}, format="json")


def test_an_rfi_with_no_time_limit_says_how_long_its_been_and_is_never_late(rfi, user):
    found = step(rfi, user)
    assert "23 days ago" in found["text"] and found["due_date"] is None and found["waiting"]
    assert found["chase"]["title"] == "RFI-29" and on_today(user, rfi) is None


def test_it_reaches_today_on_the_day_you_picked(rfi, user, today):
    remind(user, rfi, today + timedelta(days=1))
    assert on_today(user, rfi) is None
    assert remind(user, rfi, today).json()["chase_on"] == str(today)
    row = on_today(user, rfi)
    assert row["title"] == "Follow up on your RFI?" and not row["overdue"]
    remind(user, rfi, None)
    assert on_today(user, rfi) is None


def test_your_own_target_brings_it_up_without_calling_it_late(rfi, user, today):
    ContractDate.objects.filter(project=rfi.project).update(period_days=14)
    found = step(rfi, user)
    assert found["chase"]["target"]["on"] == today - timedelta(days=9) and found["due_date"] is None
    assert found["title"] == "Follow up on your RFI?" and not on_today(user, rfi)["overdue"]
    remind(user, rfi, today + timedelta(days=5))  # The day you pick replaces it.
    assert step(rfi, user)["waiting"]


def test_a_real_deadline_can_still_be_late(rfi, user, today):
    services.add_deadline(user, rfi.event, action="Reply to the RFI", start_date=rfi.sent_on, period_days=14, contract_rule="rfi_reply", issue=Issue.objects.get(rfi=rfi))
    assert step(rfi, user)["due_date"] == today - timedelta(days=9) and on_today(user, rfi)["overdue"]


def test_waiting_for_the_ipc_and_the_money(project, user, today):
    payment = Payment.objects.create(project=project, month=payments.month_start(today - timedelta(days=60)))
    sent = payments.record_statement(user, payment, today - timedelta(days=30), "500000")
    sending.remind(user, sent, today)
    [found] = whats_next.for_payment(payment, user)["items"]
    assert found["title"] == "Follow up on the IPC?" and "30 days ago" in found["text"] and not found["waiting"]
    payments.record_ipc(user, payment, today, "500000")
    sent.refresh_from_db()
    assert sent.chase_on is None  # The IPC came, so that reminder has done its job.
    payments.record_invoice(user, payment, today)
    [found] = whats_next.for_payment(payment, user)["items"]
    assert found["kind"] == "money" and found["waiting"] and "Your tax invoice went out" in found["text"]


def test_only_your_own_email_can_be_answered(rfi, user, colleague):
    """Threadline drafts a follow-up as a reply, so anyone else gets a message to copy."""
    from records.intake import receive_email
    from projects.models import MailboxConnection

    ProjectMembership.objects.create(project=rfi.project, user=colleague, role="member")
    box = MailboxConnection.objects.create(project=rfi.project, user=user, address="ruby@gulf.test", connected_at=timezone.now())
    rfi.item, _ = receive_email(box, b"From: ruby@gulf.test\nTo: o@engineer.example\nSubject: RFI-29\nMessage-ID: <r@x>\n\nPlease confirm the levels.")
    rfi.save()
    assert step(rfi, user)["follow_up_item_id"] == str(rfi.item_id)
    assert step(rfi, colleague)["follow_up_item_id"] is None and step(rfi, colleague)["chase"]["title"] == "RFI-29"


def test_a_reminder_isnt_hidden_behind_other_questions(rfi, user, today):
    issues.start(user, rfi.event, Issue.Kind.NOTICE)
    remind(user, rfi, today)
    assert on_today(user, rfi)["title"] == "Follow up on your RFI?"
