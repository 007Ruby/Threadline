import io
import json
import zipfile
from datetime import date
from types import SimpleNamespace

import pytest
from django.core.files.base import ContentFile
from docx import Document

from audit.models import AuditLog
from core.ai import AIServiceError
from records import claim_pack, services
from records.models import Attachment, Fact

pytestmark = pytest.mark.django_db
CLAUSE = SimpleNamespace(part="General Conditions", heading="20.2 Claims", text="The Contractor shall give notice within 28 days.")


class Drafter:
    def __init__(self, reply=None, error=None):
        self.reply, self.error = reply, error

    def complete(self, instructions, input):
        if self.error:
            raise self.error
        self.input = input
        return json.dumps(self.reply)


@pytest.fixture
def ai(monkeypatch):
    drafter = Drafter({"sections": [{"heading": "Background", "paragraphs": [
        "Groundwater was found on 18 November [Appendix 01].", "Pumps were hired [Appendix 02] [Appendix 09].",
    ]}]})
    monkeypatch.setattr(claim_pack, "get_provider", lambda: drafter)
    monkeypatch.setattr(claim_pack, "contract_strategy", lambda provider: SimpleNamespace(passages=lambda p, q: [CLAUSE]))
    return drafter


@pytest.fixture
def event(user, project):
    event = services.create_event(user, project, title="Groundwater ingress")
    notice = services.create_manual_item(user, project, "Notice of claim", "We give notice.", date(2026, 11, 20))
    invoice = services.create_manual_item(user, project, "Invoice INV-2291 / pumps", "AED 50,400 plus VAT", date(2026, 12, 10))
    for item in (invoice, notice):
        services.link_item(user, item, event)
    attachment = Attachment(item=invoice, filename="../INV-2291.pdf", sha256="x", content_type="application/pdf", size=4)
    attachment.file.save("inv.pdf", ContentFile(b"%PDF"), save=True)
    Fact.objects.create(project=project, event=event, item=invoice, kind="cost", label="Pump hire", value="AED 50,400", quote="AED 50,400", status="confirmed")
    Fact.objects.create(project=project, event=event, item=invoice, kind="cost", label="Unchecked", value="AED 1", quote="x", status="suggested")
    return event


def _open(content):
    pack = zipfile.ZipFile(io.BytesIO(content))
    document = Document(io.BytesIO(pack.read("claim.docx")))
    text = "\n".join(p.text for p in document.paragraphs)
    cells = "\n".join(cell.text for table in document.tables for row in table.rows for cell in row.cells)
    return pack, text, cells


def test_the_pack_holds_the_claim_and_numbered_appendices_in_date_order(user, event, ai):
    content, filename = claim_pack.build_claim_pack(user, event)
    pack, text, cells = _open(content)
    assert filename == "Claim pack - Groundwater ingress.zip"
    assert sorted(pack.namelist()) == [
        "appendices/Appendix 01 - Notice of claim.txt",
        "appendices/Appendix 02 - Invoice INV-2291 pumps.txt",
        "appendices/Appendix 02a - INV-2291.pdf",
        "claim.docx",
    ]
    assert pack.read("appendices/Appendix 02a - INV-2291.pdf") == b"%PDF"
    assert "AED 50,400 plus VAT" in pack.read("appendices/Appendix 02 - Invoice INV-2291 pumps.txt").decode()
    assert "Appendix 02a - INV-2291.pdf" in cells
    assert AuditLog.objects.filter(action="event.claim_pack_exported", before_after__appendices=2, before_after__facts=1).exists()


def test_the_claim_uses_confirmed_facts_and_real_citations_only(user, event, ai):
    _, text, cells = _open(claim_pack.build_claim_pack(user, event)[0])
    assert "Groundwater was found on 18 November [Appendix 01]." in text
    assert "Pumps were hired [Appendix 02]." in text  # the made-up Appendix 09 is gone
    assert "General Conditions, 20.2 Claims" in text
    assert "Pump hire" in cells and "Unchecked" not in cells
    assert "Unchecked" not in ai.input and "Pump hire: AED 50,400" in ai.input


def test_the_pack_still_exports_when_the_ai_is_down(user, event, ai):
    ai.error = AIServiceError("down")
    _, text, cells = _open(claim_pack.build_claim_pack(user, event)[0])
    assert claim_pack.PLACEHOLDER in text
    # The clauses found before the AI failed, and everything else, are still there.
    assert "General Conditions, 20.2 Claims" in text and "Pump hire" in cells


def test_the_pack_says_when_no_contract_is_uploaded(user, event, ai, monkeypatch):
    monkeypatch.setattr(claim_pack, "contract_strategy", lambda provider: SimpleNamespace(passages=lambda p, q: []))
    _, text, _ = _open(claim_pack.build_claim_pack(user, event)[0])
    assert "No contract passages were found" in text


def test_unsafe_names_cannot_leave_the_appendices_folder():
    assert claim_pack._safe("../../etc/passwd") == "etcpasswd"
    assert claim_pack._safe("..") == "record"


def test_unfiled_records_and_their_facts_are_left_out(user, event, ai):
    from records.models import Item
    invoice = Item.objects.get(title__startswith="Invoice")
    services.unlink_item(user, invoice, event)
    pack, _, cells = _open(claim_pack.build_claim_pack(user, event)[0])
    assert [n for n in pack.namelist() if n.startswith("appendices/")] == ["appendices/Appendix 01 - Notice of claim.txt"]
    assert "Pump hire" not in cells


def test_the_api_downloads_the_zip(manager_api, project, event, ai, other_project):
    response = manager_api.post(f"/api/projects/{project.pk}/events/{event.pk}/claim-pack/")
    assert response.status_code == 200
    assert response["Content-Type"] == "application/zip"
    assert response["Content-Disposition"] == 'attachment; filename="Claim pack - Groundwater ingress.zip"'
    assert zipfile.ZipFile(io.BytesIO(response.content)).namelist()
    assert manager_api.post(f"/api/projects/{other_project.pk}/events/{event.pk}/claim-pack/").status_code == 404
