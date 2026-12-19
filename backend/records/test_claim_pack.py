import io
import zipfile
from datetime import date
from types import SimpleNamespace

import pytest
from django.core.files.base import ContentFile
from docx import Document

from audit.models import AuditLog
from core.ai import AIServiceError
from records import claim_pack, services
from records.drafts import create_draft, publish
from records.models import Attachment, Draft, Fact, Item

pytestmark = pytest.mark.django_db
CLAUSE = SimpleNamespace(part="General Conditions", heading="20.2 Claims", text="The Contractor shall give notice within 28 days.")
BODY = "## Background\n\nGroundwater was found on 18 November [S1].\n\nPumps were hired at **AED 50,400** [S2]."


@pytest.fixture(autouse=True)
def contract(monkeypatch):
    monkeypatch.setattr(claim_pack, "get_provider", lambda: object())
    monkeypatch.setattr(claim_pack, "contract_strategy", lambda provider: SimpleNamespace(passages=lambda p, q: [CLAUSE]))


@pytest.fixture
def event(user, project):
    event = services.create_event(user, project, title="Groundwater ingress")
    notice = services.create_manual_item(user, project, "Notice of claim", "We give notice.", date(2026, 11, 20))
    invoice = services.create_manual_item(user, project, "Invoice INV-2291 / pumps", "AED 50,400 plus VAT", date(2026, 12, 10))
    uncited = services.create_manual_item(user, project, "Site diary", "Rain.", date(2026, 12, 1))
    for item in (invoice, notice, uncited):
        services.link_item(user, item, event)
    attachment = Attachment(item=invoice, filename="../INV-2291.pdf", sha256="x", content_type="application/pdf", size=4)
    attachment.file.save("inv.pdf", ContentFile(b"%PDF"), save=True)
    Fact.objects.create(project=project, event=event, item=invoice, kind="cost", label="Pump hire", value="AED 50,400", quote="AED 50,400", status="confirmed")
    Fact.objects.create(project=project, event=event, item=invoice, kind="cost", label="Unchecked", value="AED 1", quote="x", status="suggested")
    return event


@pytest.fixture
def published(user, event):
    """A claim published to the event, citing the invoice first and the notice second."""
    invoice, notice = (Item.objects.get(title__startswith=t) for t in ("Invoice", "Notice"))
    draft = create_draft(user, event, "claim", "Groundwater claim", BODY, {"S1": str(notice.pk), "S2": str(invoice.pk)})
    return publish(user, draft)


def _open(content):
    pack = zipfile.ZipFile(io.BytesIO(content))
    document = Document(io.BytesIO(pack.read("claim.docx")))
    text = "\n".join(p.text for p in document.paragraphs)
    cells = "\n".join(cell.text for table in document.tables for row in table.rows for cell in row.cells)
    return pack, text, cells


def test_only_a_published_claim_can_be_exported(user, event):
    with pytest.raises(claim_pack.NoPublishedClaim):
        claim_pack.build_claim_pack(user, event)


def test_the_pack_holds_the_published_claim_and_its_cited_records_as_appendices(user, event, published):
    content, filename = claim_pack.build_claim_pack(user, event)
    pack, text, cells = _open(content)
    assert filename == "Claim pack - Groundwater claim.zip"
    # Only cited records, in date order: the uncited diary stays out.
    assert sorted(pack.namelist()) == [
        "appendices/Appendix 01 - Notice of claim.txt",
        "appendices/Appendix 02 - Invoice INV-2291 pumps.txt",
        "appendices/Appendix 02a - INV-2291.pdf",
        "claim.docx",
    ]
    assert pack.read("appendices/Appendix 02a - INV-2291.pdf") == b"%PDF"
    assert "Appendix 02a - INV-2291.pdf" in cells
    assert AuditLog.objects.filter(action="event.claim_pack_exported", before_after__version=1, before_after__appendices=2).exists()


def test_the_claim_text_is_the_published_version_with_appendix_numbers(user, event, published):
    _, text, cells = _open(claim_pack.build_claim_pack(user, event)[0])
    assert "Groundwater was found on 18 November [Appendix 01]." in text
    assert "Pumps were hired at AED 50,400 [Appendix 02]." in text
    assert "Background" in text and "version 1, published" in text
    assert "General Conditions, 20.2 Claims" in text
    assert "Pump hire" in cells and "Unchecked" not in cells


def test_the_newest_published_version_is_exported(user, event, published):
    draft = Draft.objects.get()
    draft.body = BODY.replace("18 November", "17 November")
    draft.save()
    publish(user, draft)
    _, text, _ = _open(claim_pack.build_claim_pack(user, event)[0])
    assert "17 November" in text and "version 2" in text


def test_the_pack_exports_without_the_ai_or_a_contract(user, event, published, monkeypatch):
    def down():
        raise AIServiceError("down")

    monkeypatch.setattr(claim_pack, "get_provider", down)
    _, text, _ = _open(claim_pack.build_claim_pack(user, event)[0])
    assert "No contract passages were found" in text and "Groundwater was found" in text


def test_unsafe_names_cannot_leave_the_appendices_folder():
    assert claim_pack._safe("../../etc/passwd") == "etcpasswd"
    assert claim_pack._safe("..") == "record"


def test_the_api_downloads_the_zip_or_explains_why_not(manager_api, project, user, event, other_project):
    url = f"/api/projects/{project.pk}/events/{event.pk}/claim-pack/"
    refused = manager_api.post(url)
    assert refused.status_code == 400 and "Publish a claim" in refused.json()["detail"]
    invoice = Item.objects.get(title__startswith="Invoice")
    publish(user, create_draft(user, event, "claim", "Groundwater claim", "Pumps [S1].", {"S1": str(invoice.pk)}))
    response = manager_api.post(url)
    assert response.status_code == 200 and response["Content-Type"] == "application/zip"
    assert response["Content-Disposition"] == 'attachment; filename="Claim pack - Groundwater claim.zip"'
    assert manager_api.post(f"/api/projects/{other_project.pk}/events/{event.pk}/claim-pack/").status_code == 404
