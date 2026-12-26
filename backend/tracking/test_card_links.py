"""A card's link opens the record where the person reading it can actually see it."""
from datetime import date

import pytest

from projects.models import ProjectMembership
from records import services
from records.models import AISuggestion
from tracking import suggestions
from tracking.models import Payment

T = AISuggestion.Type


@pytest.fixture
def payment(project, user, colleague):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    ProjectMembership.objects.create(project=project, user=colleague, role="member")
    return Payment.objects.create(project=project, month=date(2026, 10, 1))


def card(payment, item, viewer):
    made = suggestions.propose(None, T.IPC_RECEIVED, sources=[{"item_id": str(item.pk), "quote": ""}], payment=payment, reason="October is waiting for it.")
    return suggestions.card(made, viewer)["sources"][0]


def test_your_own_unfiled_email_opens_in_your_inbox(payment, user):
    item = services.create_manual_item(user, payment.project, "IPC 7", "", date(2026, 12, 10))
    assert card(payment, item, user)["link"] == f"/?item={item.pk}"


def test_a_colleagues_filed_email_opens_on_the_payment(payment, user, colleague):
    """It isn't in your inbox, so an inbox link would open nothing."""
    item = services.create_manual_item(colleague, payment.project, "IPC 7", "", date(2026, 12, 10))
    other = services.create_event(user, payment.project, title="Minutes")
    services.file_item(colleague, item, [other, payment.file])
    assert card(payment, item, user)["link"] == f"/payments?payment={payment.pk}&item={item.pk}"
