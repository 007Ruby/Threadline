"""Payments on the calendar, and in what the chatbot reads."""
from datetime import date

import pytest

from assistant.context import ContextBuilder
from conftest import api_client
from core.ai import FakeProvider
from projects.models import ProjectMembership
from tracking import payments
from tracking.models import ContractDate, Payment


@pytest.fixture
def october(project, user, colleague):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    ProjectMembership.objects.create(project=project, user=colleague, role="member")
    return Payment.objects.create(project=project, month=date(2026, 10, 1))


def url(payment, suffix=""):
    return f"/api/projects/{payment.project_id}/{suffix}"


def test_payment_due_dates_are_on_the_calendar(october, user):
    ContractDate.objects.create(project=october.project, rule="ipc", state="period", period_days=28, counted_from="statement_received", confirmed_by=user)
    payments.record_statement(user, october, date(2026, 11, 14))
    entry = api_client(user).get(url(october, "calendar/?month=2026-12")).json()["2026-12-12"]["entries"][0]
    assert entry["label"] == "Due: IPC, October" and entry["payment_id"] == str(october.pk)


def test_the_chatbot_reads_each_payments_status_and_amounts(october, user):
    payments.record_ipc(user, october, date(2026, 12, 10), "3920000")
    text = ContextBuilder(october.project, user, FakeProvider()).build("When will IPC 7 be paid?").text
    assert "October 2026 payment: Statement" in text and "certified 3920000.00" in text
