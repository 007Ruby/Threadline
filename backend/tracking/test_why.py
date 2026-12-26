"""Why? always says where a date comes from, with links to check it."""
from datetime import timedelta

import pytest
from django.utils import timezone

from conftest import api_client
from projects.models import ProjectMembership
from records import services
from tracking import issues, payments, sending, whats_next, why
from tracking.models import ContractDate, Issue, Payment


@pytest.fixture
def today():
    return timezone.localdate()


@pytest.fixture
def event(project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    return services.create_event(user, project, title="Hoarding")


def linked(found):
    """Something to open for what started it: the record itself, or the page the date is on."""
    return (found["record"] or found["place"])["link"]


def test_a_date_counted_from_a_sent_letter_opens_that_letter(event, project, user, today):
    ContractDate.objects.create(project=project, rule="rfi_reply", state="period", period_days=14, confirmed_by=user, source_quote="within 14 days")
    letter = services.create_manual_item(user, project, "RFI-29 letter", "", today - timedelta(days=5))
    services.file_item(user, letter, [event])
    issues.start(user, event, Issue.Kind.QUESTION)
    sending.mark_sent(user, project, kind="rfi", title="RFI-29", sent_on=today - timedelta(days=5), event=event, item=letter)
    found = whats_next.for_event(event, user)["items"][0]["why"]
    assert found["record"]["link"] == f"/events/{event.pk}?item={letter.pk}" and found["clause"]["quote"] == "within 14 days"


def test_with_no_record_it_opens_the_event(event, project, user, today):
    deadline = services.add_deadline(user, event, action="Send the logs", start_date=today, period_days=3)
    found = api_client(user).get(f"/api/projects/{project.pk}/deadlines/{deadline.pk}/source/").json()["why"]
    assert found["entered_by"] and linked(found) == f"/events/{event.pk}"


def test_a_date_moved_by_hand_shows_both(event, user, today):
    deadline = services.add_deadline(user, event, action="Send the logs", start_date=today, period_days=3)
    deadline.due_date_override, deadline.override_reason = today + timedelta(days=9), "Agreed on site"
    deadline.save()
    found = why.of_deadline(deadline, user)
    assert found["due"] == today + timedelta(days=3) and found["changed"] == {"to": today + timedelta(days=9), "reason": "Agreed on site"}


def test_every_payment_date_has_something_to_open(project, user, today):
    for rule, days in (("monthly_statement", 7), ("ipc", 28), ("payment", 56)):
        ContractDate.objects.create(project=project, rule=rule, state="period", period_days=days, confirmed_by=user)
    payment = Payment.objects.create(project=project, month=payments.month_start(today))
    payments.record_statement(user, payment, today)
    payments.record_ipc(user, payment, today, "100")
    for rule in ("monthly_statement", "ipc", "payment"):
        found = why.of_payment(payment, rule)
        assert found["started"] and linked(found).startswith(f"/payments?payment={payment.pk}")


def test_a_target_says_who_set_it(event, project, user, today):
    ContractDate.objects.create(project=project, rule="rfi_reply", state="not_found", period_days=14, confirmed_by=user)
    issues.start(user, event, Issue.Kind.QUESTION)
    sending.mark_sent(user, project, kind="rfi", title="RFI-29", sent_on=today, event=event)
    [found] = whats_next.for_event(event, user)["items"]
    assert found["due_date"] is None and found["why"]["origin"] == "target"
    assert found["why"]["target_by"] == (user.display_name or user.username) and found["why"]["due"] == today + timedelta(days=14)


def test_a_payment_on_the_calendar_brings_its_why(project, user, today):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    ContractDate.objects.create(project=project, rule="ipc", state="period", period_days=1, counted_from="statement_sent", confirmed_by=user)
    payment = Payment.objects.create(project=project, month=payments.month_start(today))
    payments.record_statement(user, payment, today)
    due = today + timedelta(days=1)
    days = api_client(user).get(f"/api/projects/{project.pk}/calendar/?month={due:%Y-%m}").json()
    entry = next(e for e in days[str(due)]["entries"] if e.get("payment_id"))
    assert entry["why"]["days"] == 1 and entry["why"]["place"]["link"] == f"/payments?payment={payment.pk}"
