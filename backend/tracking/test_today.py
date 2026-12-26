"""Today: one link for each event and payment that needs someone, most urgent first."""
from datetime import timedelta

import pytest
from django.utils import timezone

from conftest import api_client
from projects.models import ProjectMembership
from records import services
from tracking import issues, payments, sending
from tracking.models import ContractDate, Issue, Payment


@pytest.fixture
def today(project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    return timezone.localdate()


def get(user, project):
    return api_client(user).get(f"/api/projects/{project.pk}/today/").json()


def test_an_event_shows_once_with_its_most_urgent_thing(project, user, today):
    event = services.create_event(user, project, title="Groundwater")
    services.add_deadline(user, event, action="Return the pumps", start_date=today, period_days=30)
    services.add_deadline(user, event, action="Send the records", start_date=today, period_days=2)
    [row] = get(user, project)["items"]
    assert row["title"] == "Send the records" and row["event"] == {"id": str(event.pk), "title": "Groundwater"}
    assert row["more"] == 1 and not row["overdue"]


def test_what_needs_nothing_is_left_off(project, user, today):
    services.create_event(user, project, title="Quiet event")
    waiting = services.create_event(user, project, title="Waiting for an answer")
    issues.start(user, waiting, Issue.Kind.QUESTION)
    ContractDate.objects.create(project=project, rule="rfi_reply", state="period", period_days=7, counted_from="rfi_sent", confirmed_by=user)
    sending.mark_sent(user, project, kind="rfi", title="RFI 12", sent_on=today, event=waiting)
    closed = services.create_event(user, project, title="Closed event")
    services.add_deadline(user, closed, action="Old", start_date=today, period_days=1)
    services.update_event(user, closed, status="closed")
    assert get(user, project)["items"] == []


def test_the_most_urgent_comes_first_across_events_and_payments(project, user, today):
    ContractDate.objects.create(project=project, rule="ipc", state="period", period_days=28, counted_from="statement_sent", confirmed_by=user)
    late = Payment.objects.create(project=project, month=payments.month_start(today - timedelta(days=100)))
    payments.record_statement(user, late, today - timedelta(days=60))
    event = services.create_event(user, project, title="Groundwater")
    services.add_deadline(user, event, action="Send the records", start_date=today, period_days=2)
    first, second, *_ = get(user, project)["items"]  # Then this month's and last month's statements.
    assert first["overdue"] and first["title"].endswith(" IPC") and first["payment"]["id"] == str(late.pk)
    assert second["event"]["title"] == "Groundwater"


def test_managers_see_what_colleagues_asked_them_to_check(project, user, colleague, today):
    ProjectMembership.objects.create(project=project, user=colleague, role="member")
    api_client(colleague).post(f"/api/projects/{project.pk}/contract-dates/notice/ask/")
    assert get(user, project)["asked"][0]["rule"] == "notice" and get(colleague, project)["asked"] == []


def test_it_says_when_something_late_is_with_the_engineer_or_the_employer(project, user):
    """You chase the person whose turn it is: the Engineer certifies, the Employer pays."""
    from datetime import timedelta

    from django.utils import timezone

    from tracking import payments, whats_next
    from tracking.models import ContractDate, Payment

    today = timezone.localdate()
    for rule, days in (("ipc", 28), ("payment", 56)):
        ContractDate.objects.create(project=project, rule=rule, state="period", period_days=days, counted_from="statement_received", confirmed_by=user)
    payment = Payment.objects.create(project=project, month=payments.month_start(today))
    [statement] = whats_next.for_payment(payment, user)["items"]
    payments.record_statement(user, payment, today - timedelta(days=70))
    [ipc] = whats_next.for_payment(payment, user)["items"]
    payments.record_ipc(user, payment, today - timedelta(days=20), "100")
    payments.need_invoice(user, payment, False)
    [money] = whats_next.for_payment(payment, user)["items"]
    assert [statement["holder"], ipc["holder"], money["holder"]] == [None, "engineer", "employer"]
    from tracking.today import today_for

    assert today_for(project, user)["items"][0]["holder"] == "employer"
