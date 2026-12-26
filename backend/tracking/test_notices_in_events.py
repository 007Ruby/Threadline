"""Notices and claims are only on events, where their next steps and due dates are."""
from datetime import date

import pytest

from conftest import api_client
from projects.models import ProjectMembership
from tracking.models import Payment, SentRecord


@pytest.fixture
def base(project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    payment = Payment.objects.create(project=project, month=date(2026, 10, 1))
    return f"/api/projects/{project.pk}/payments/{payment.pk}/"


@pytest.mark.parametrize("kind", ["notice", "claim"])
def test_neither_can_be_written_on_a_payment(user, base, kind):
    assert api_client(user).post(base + "drafts/", {"kind": kind}, format="json").status_code == 400


@pytest.mark.parametrize("kind", ["notice", "claim"])
def test_neither_can_be_recorded_as_sent_on_a_payment(user, base, kind):
    body = {"kind": kind, "title": "Notice", "sent_on": "2026-12-01"}
    assert api_client(user).post(base + "sent/", body, format="json").status_code == 400
    assert not SentRecord.objects.exists()
