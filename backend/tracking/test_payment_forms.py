"""Payment cards open a filled-in form, and record only what a person checked."""
from datetime import date
from decimal import Decimal

import pytest

from conftest import api_client
from projects.models import ProjectMembership
from records import services
from records.models import AISuggestion
from tracking import payments, suggestions
from tracking.models import Payment

T = AISuggestion.Type


@pytest.fixture
def october(project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    payment = Payment.objects.create(project=project, month=date(2026, 10, 1))
    payments.record_statement(user, payment, date(2026, 11, 14), "4850000")
    return payment


def ipc_card(user, payment, body="IPC 7 is certified at AED 3,920,000. Deducted: AED 930,000 of preliminaries not supported."):
    item = services.create_manual_item(user, payment.project, "Interim Payment Certificate No. 7", body, date(2026, 12, 10))
    return suggestions.propose(None, T.IPC_RECEIVED, sources=[{"item_id": str(item.pk), "quote": ""}], payment=payment, reason="Its subject says No. 7.")


def accept(user, card, form=None):
    return api_client(user).post(f"/api/projects/{card.project_id}/suggestions/{card.pk}/accept/", {"form": form} if form else {}, format="json")


def test_the_form_starts_with_what_the_email_says(october, user):
    data = suggestions.card(ipc_card(user, october), user)
    assert data["title"] == "Is this the IPC for October?" and data["action"] == "Check and record it"
    assert data["form"]["on"] == "2026-12-10" and data["form"]["amount"] == "3920000.00"
    assert data["form"]["quote"] == "IPC 7 is certified at AED 3,920,000."
    assert [(line["kind"], line["amount"]) for line in data["form"]["lines"]] == [("refused", "930000.00")]
    assert data["payment"]["asked"] == Decimal("4850000") and data["edits"] == []


def test_an_email_with_no_amount_leaves_it_blank(october, user):
    assert suggestions.card(ipc_card(user, october, "Please see attached."), user)["form"]["amount"] is None


def test_the_checked_figures_are_recorded_with_the_refused_work(october, user):
    card = ipc_card(user, october)
    form = {"on": "2026-12-11", "amount": "3920000", "lines": [{"kind": "retention", "amount": "400000"}, {"kind": "refused", "amount": "530000"}]}
    assert accept(user, card, form).status_code == 200
    october.refresh_from_db()
    assert october.certified_on == date(2026, 12, 11) and october.certified_amount == Decimal("3920000")
    assert payments.refused_amount(october) == Decimal("530000")
    assert october.file.item_links.filter(item__title="Interim Payment Certificate No. 7").exists()  # The email is kept with it.


def test_nothing_is_recorded_from_the_reading_alone(october, user):
    card = ipc_card(user, october)
    assert accept(user, card).status_code == 400
    response = accept(user, card, {"on": "2026-12-10", "amount": ""})
    assert response.status_code == 400 and "Edit" not in str(response.json()) and "amount certified" in str(response.json())
    october.refresh_from_db()
    card.refresh_from_db()
    assert october.certified_on is None and card.status == "pending"


def test_a_shortfall_nobody_explained_is_asked_about_once(october, user):
    payments.record_ipc(user, october, date(2026, 12, 10), "3920000", [{"kind": "retention", "amount": "392000"}])
    from tracking.whats_next import for_payment

    step = next(s for s in for_payment(october, user)["items"] if s["kind"] == "unexplained")
    assert step["title"] == "Why wasn't AED 538,000 certified?"
    url = f"/api/projects/{october.project_id}/payments/{october.pk}/explain/"
    assert api_client(user).post(url, {"kind": "penalty"}, format="json").status_code == 400
    assert api_client(user).post(url, {"kind": "refused"}, format="json").json()["refused"] == 538000
    kinds = [s["kind"] for s in for_payment(october, user)["items"]]
    assert "unexplained" not in kinds and "refused" in kinds  # Now it asks what to do about it.
    assert api_client(user).post(url, {"kind": "refused"}, format="json").status_code == 400


def test_correcting_a_figure_keeps_what_was_decided(october, user):
    payments.record_ipc(user, october, date(2026, 12, 10), "3920000", [{"kind": "refused", "amount": "610000"}, {"kind": "refused", "amount": "320000"}])
    payments.decide_refused(user, october.lines.get(amount=610000), "accepted")
    payments.record_ipc(user, october, date(2026, 12, 11), "3920000", [{"kind": "refused", "amount": "610000"}, {"kind": "retention", "amount": "320000"}])
    assert set(october.lines.values_list("kind", "decision")) == {("refused", "accepted"), ("retention", "open")}
