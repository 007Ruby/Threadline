"""Payment health: early, late or still waiting, month by month and on average."""
from datetime import date

import pytest

from conftest import api_client
from projects.models import ProjectMembership
from tracking import health, payments
from tracking.models import ContractDate, Payment

TODAY = date(2026, 12, 26)


@pytest.fixture
def deadlines(project, user):
    for rule, days in (("ipc", 28), ("payment", 56)):
        ContractDate.objects.create(project=project, rule=rule, state="period", period_days=days, counted_from="statement_received", confirmed_by=user)


def month(user, project, number, sent, certified=None, paid=None, amount="100"):
    payment = Payment.objects.create(project=project, month=date(2026, number, 1))
    payments.record_statement(user, payment, sent, amount)
    if certified:
        payments.record_ipc(user, payment, certified, amount)
    if paid:
        payments.record_receipt(user, payment, paid, amount)
    return payment


def steps(payment):
    found = health.of_payment(payment, TODAY)
    return [(found[key]["state"], found[key]["days"]) for key in ("certification", "payment")]


def test_each_step_is_held_against_its_own_deadline(deadlines, project, user):
    # Sent 7 July: the IPC is due 4 August and the money 1 September.
    assert steps(month(user, project, 6, date(2026, 7, 7), date(2026, 8, 1), date(2026, 9, 19))) == [("early", -3), ("late", 18)]
    assert steps(month(user, project, 7, date(2026, 7, 7), date(2026, 8, 4), date(2026, 9, 1))) == [("on_time", 0), ("on_time", 0)]


def test_something_late_and_still_waiting_counts_up_to_today(deadlines, project, user):
    assert steps(month(user, project, 8, date(2026, 9, 7), date(2026, 9, 30))) == [("early", -5), ("still_late", 54)]


def test_the_money_isnt_judged_before_the_certificate(deadlines, project, user):
    assert steps(month(user, project, 9, date(2026, 10, 8))) == [("still_late", 51), ("not_started", None)]
    assert steps(Payment.objects.create(project=project, month=date(2026, 12, 1))) == [("not_started", None), ("not_started", None)]


def test_a_part_payment_isnt_paid_until_the_rest_arrives(deadlines, project, user):
    payment = month(user, project, 6, date(2026, 7, 7), date(2026, 8, 1))
    payments.record_receipt(user, payment, date(2026, 8, 20), "60")
    assert steps(payment)[1][0] == "still_late"
    payments.record_receipt(user, payment, date(2026, 9, 3), "40")
    assert steps(payment)[1] == ("late", 2)


def test_with_no_deadline_it_says_how_long_it_took_and_never_late(project, user):
    payment = month(user, project, 6, date(2026, 7, 7), date(2026, 8, 2))
    assert steps(payment) == [("took", 26), ("waiting", 146)]
    average = health.averages([health.of_payment(payment, TODAY)])
    assert average["certification"] == {"against": "none", "days": 26, "count": 1, "still_waiting": 0} and average["payment"] is None


def test_the_average_includes_what_is_still_late(deadlines, project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    months = [
        month(user, project, 6, date(2026, 7, 7), date(2026, 8, 1), date(2026, 9, 19)),  # 3 early, then 18 late.
        month(user, project, 8, date(2026, 9, 7), date(2026, 9, 30)),  # 5 early, then 54 late so far.
    ]
    found = health.averages([health.of_payment(p, TODAY) for p in months])
    assert found["certification"] == {"against": "deadline", "days": -4, "count": 2, "still_waiting": 0}
    assert found["payment"] == {"against": "deadline", "days": 36, "count": 2, "still_waiting": 1}
    data = api_client(user).get(f"/api/projects/{project.pk}/payments/").json()
    assert data["health"]["certification"]["days"] == -4
    assert next(row for row in data["payments"] if row["month"] == "2026-06-01")["health"]["payment"] == {"state": "late", "days": 18, "due": "2026-09-01", "on": "2026-09-19"}


def test_nothing_to_count_gives_no_average(project):
    assert health.averages([]) == {"certification": None, "payment": None}
