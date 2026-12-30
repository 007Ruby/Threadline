"""What changed since the contract was signed: orders and agreed claims on one side, signed amendments on the other."""
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from conftest import api_client
from contracts.models import ContractDocument, ContractPart
from contracts.services import ingest_contract
from core.simple_pdf import simple_pdf
from projects.models import ProjectMembership
from records import services
from tracking import contract_changes, contract_dates, disputes, issues, sending, variations
from tracking.models import ContractDate, Issue

SAMA = (Path(__file__).parents[1] / "contracts" / "fixtures" / "sama_buildco_contract.pdf").read_bytes()
AMENDMENT = simple_pdf([["AMENDMENT NO. 1", "This Amendment is made between the Employer and the Contractor and signed by both of them on the date below.",
                         "14.7 Payment. The Employer shall pay the amount certified within 45 days after the Engineer receives the Statement.",
                         "All other terms of the Contract stay as they are, and this Amendment is read together with it."]])


@pytest.fixture
def base(project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    return project


def get(user, project):
    return api_client(user).get(f"/api/projects/{project.pk}/contract/changes/").json()


def ordered(user, project, title, number, amount, days, on=date(2026, 12, 1), **more):
    found = variations.add(user, project, title, instructed_on=date(2026, 11, 1), began="requested", **more)
    variations.record_price(user, found, date(2026, 11, 10), amount, days)
    return variations.record_order(user, found, on, number, amount, days)


def test_the_price_and_date_are_read_from_the_contract_and_accepted_by_a_manager(base, user, colleague):
    ingest_contract(user, base, SAMA, "SAMA")
    found = get(user, base)
    assert found["suggested"]["price"]["value"] == 150000000 and found["suggested"]["completion_on"]["value"] == "2027-10-31"
    assert "150,000,000" in found["suggested"]["price"]["clause"]["quote"] and found["price"]["now"] is None  # Not until someone accepts it.
    url = f"/api/projects/{base.pk}/contract/changes/"
    ProjectMembership.objects.create(project=base, user=colleague)
    body = {"price": "150000000", "completion_on": "2027-10-31"}
    assert api_client(colleague).post(url, body, format="json").status_code == 403
    assert api_client(user).post(url, body, format="json").json()["price"]["now"] == 150000000


def test_an_order_changes_the_price_and_the_date_with_its_reason(base, user):
    contract_changes.set_basics(user, base, "150000000", date(2027, 10, 31))
    found = ordered(user, base, "Podium planters", "VO-07", "310000", 6)
    email = services.create_manual_item(user, base, "Variation Order VO-07", "VO-07 adds six planters for AED 310,000 and 6 days.", date(2026, 12, 1))
    services.file_item(user, email, [found.event])
    data = get(user, base)
    assert data["price"] == {"original": 150000000.0, "change": 310000.0, "now": 150310000.0}
    assert data["completion"] == {"original": "2027-10-31", "days": 6, "now": "2027-11-06"}
    [row] = data["work"]
    assert (row["number"], row["label"]) == ("VO-07", "Variation order") and row["event"]["link"] == f"/events/{found.event_id}"
    assert row["record"]["quote"] == "VO-07 adds six planters for AED 310,000 and 6 days."


def test_nothing_changes_without_an_order(base, user):
    found = variations.add(user, base, "Lobby stone", instructed_on=date(2026, 11, 1), began="noticed")
    variations.record_price(user, found, date(2026, 11, 10), "50000", 2)
    variations.record_answer(user, found, "agreed", date(2026, 12, 1))
    assert get(user, base)["work"] == []  # Agreed in an email isn't an order.
    variations.record_order(user, found, date(2026, 12, 5), "VO-08")
    assert [row["number"] for row in get(user, base)["work"]] == ["VO-08"]
    variations.clear_order(user, found)
    assert get(user, base)["work"] == []  # Taking the order back takes its change back.


def test_an_order_with_no_price_is_listed_as_not_agreed(base, user):
    found = variations.add(user, base, "Exit signs", instructed_on=date(2026, 11, 1), began="requested")
    variations.record_order(user, found, date(2026, 11, 3), "VO-09")
    [row] = get(user, base)["work"]
    assert row["amount"] is None and row["note"] == "Ordered, but its price isn't agreed yet."


def test_a_claim_counts_for_what_was_agreed(base, user):
    event = services.create_event(user, base, title="Gate 4 detour")
    sending.mark_sent(user, base, kind="notice", title="Notice", sent_on=date(2026, 9, 25), event=event)
    sending.mark_sent(user, base, kind="claim", title="Claim", sent_on=date(2026, 10, 30), event=event)
    issue = Issue.objects.get(event=event)
    issues.record_agreed(user, issue, 4, "30000")
    assert get(user, base)["work"] == []  # Nothing says the Engineer answered yet.
    disputes.reject(user, issue, date(2026, 11, 20))
    [row] = get(user, base)["work"]
    assert (row["label"], row["amount"], row["days"], row["note"]) == ("Claim", 30000.0, 4, "The rest is still open.")
    issue.refresh_from_db()
    issues.settle(user, issue, "rejection_accepted")
    assert get(user, base)["work"][0]["note"] == ""
    services.bin_event(user, event)
    assert get(user, base)["work"] == []


# Amendments --------------------------------------------------------------------------------------------------------

def add(user, project, action="use", **body):
    api, url = api_client(user), f"/api/projects/{project.pk}/contract"
    sent = api.post(f"{url}/upload/", {"file": SimpleUploadedFile("Amendment No. 1.pdf", AMENDMENT), "kind": "amendment"}, format="multipart")
    if sent.status_code != 201:
        return sent
    return api.post(f"{url}/uploads/{sent.json()['id']}/{action}/", body, format="json")


def test_an_amendment_needs_a_contract_and_two_signatures(base, user):
    assert "Upload the contract first" in add(user, base).json()["file"]
    ingest_contract(user, base, SAMA, "SAMA")
    assert "both sides have signed" in add(user, base, signed=False, signed_on="2026-12-01").json()["signed"]
    assert "signed_on" in add(user, base, signed=True).json()
    assert "future" in add(user, base, signed=True, signed_on=str(timezone.localdate() + timedelta(days=2))).json()["signed_on"]
    assert get(user, base)["terms"] == []


def test_an_amendment_sits_beside_the_contract_and_ranks_first(base, user):
    ingest_contract(user, base, SAMA, "SAMA")
    ContractPart.objects.filter(project=base, name__startswith="Part II").update(precedence_rank=1)
    assert add(user, base, signed=True, signed_on="2026-12-01").status_code == 204
    parts = {part["name"]: part["precedence_rank"] for part in api_client(user).get(f"/api/projects/{base.pk}/contract/").json()["parts"]}
    assert parts["Amendment: Amendment No. 1"] == 1 and parts["Part II \u2014 Particular Conditions of Contract"] == 2
    text = api_client(user).get(f"/api/projects/{base.pk}/contract/text/").json()["parts"]
    assert len(text) == 8 and text[-1]["name"].startswith("Amendment")  # The contract itself is still all there.
    assert "already added" in add(user, base).json()["file"]


def test_an_amendment_only_suggests_new_dates_until_a_manager_accepts(base, user):
    ingest_contract(user, base, SAMA, "SAMA")
    ContractDate.objects.create(project=base, rule="payment", state="period", period_days=56, counted_from="statement_received", confirmed_by=user)
    add(user, base, signed=True, signed_on="2026-12-01")
    chunk = ContractDocument.objects.get(doc_type="amendment").versions.get().chunks.get(clause_refs__contains=["14.7"])
    row = contract_dates.row(base, "payment")
    row.suggested = {"state": "period", "period_days": 45, "day_basis": "calendar", "counted_from": "statement_received", "chunk_id": str(chunk.pk), "label": "Amendment", "quote": "within 45 days"}
    row.save()
    [terms] = get(user, base)["terms"]
    assert terms["on"] == "2026-12-01" and terms["dates"][0] | {"quote": ""} == {"rule": "payment", "label": "Payment", "from": "56 days", "to": "45 days", "status": "suggested", "quote": ""}
    contract_dates.agree(user, base, "payment")
    assert get(user, base)["terms"][0]["dates"][0]["from"] == "56 days" and get(user, base)["terms"][0]["dates"][0]["status"] == "confirmed"


def test_the_chatbot_is_told_where_the_price_stands(base, user):
    contract_changes.set_basics(user, base, "150000000", date(2027, 10, 31))
    ordered(user, base, "Podium planters", "VO-07", "310000", 6)
    said = contract_changes.words(base)
    assert "AED 150,000,000 when signed, AED 150,310,000 with the changes below" in said and "Variation order VO-07 on 2026-12-01, Podium planters: AED 310,000 and 6 days." in said


def test_an_amendment_email_opens_the_check_with_its_file(base, user):
    from django.core.files.base import ContentFile

    from contracts.services import waiting
    from records.models import AISuggestion, Attachment
    from tracking import suggestions

    ingest_contract(user, base, SAMA, "SAMA")
    event = services.create_event(user, base, title="Contract terms")
    email = services.create_manual_item(user, base, "Amendment No. 1", "Amendment No. 1 is attached, signed by both parties.", date(2026, 12, 1))
    services.file_item(user, email, [event])
    card = suggestions.propose(event, AISuggestion.Type.AMENDMENT, sources=[{"item_id": str(email.pk), "quote": "signed by both parties"}])
    assert suggestions.accept(user, card)["link"] == f"/contract?amendment={event.pk}"  # No file, so they pick it.
    card = suggestions.propose(event, AISuggestion.Type.AMENDMENT, sources=[{"item_id": str(email.pk), "quote": "signed by both parties"}], key="again")
    held = Attachment(item=email, filename="Amendment No. 1.pdf", content_type="application/pdf", size=1, sha256="", pages=1)
    held.file.save("a.pdf", ContentFile(AMENDMENT), save=False)
    held.save()
    assert suggestions.accept(user, card)["link"] == "/contract"
    assert waiting(base).document.event == event and get(user, base)["terms"] == []  # Held for checking, not applied.
    assert Decimal("0") == contract_changes.ZERO
