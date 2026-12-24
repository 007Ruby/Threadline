"""Download claim: one PDF whose facts jump to the exact appendix page and back, plus a Word copy."""
from io import BytesIO

import pytest
from docx import Document
from pypdf import PdfReader
from reportlab.pdfgen import canvas

from conftest import api_client
from drafting.conftest import Script
from drafting.models import Draft
from drafting.publishing import publish
from drafting.writer import write_version
from records.attachments import store_attachments

pytestmark = pytest.mark.django_db


def two_page_pdf():
    """A hire report whose second page holds the quoted words."""
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.drawString(72, 750, "Crane hire report, page one.")
    pdf.showPage()
    pdf.drawString(72, 750, "Standby charges were AED 4,200 per day for TC-1.")
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


@pytest.fixture
def published(site, user, script):
    store_attachments(site.external, [("Hire report.pdf", "application/pdf", two_page_pdf()), ("Rates.xlsx", "application/vnd.ms-excel", b"PK")])
    script.provider = Script({
        "title": "Claim: TC-1 breakdown",
        "sections": [{"heading": "Facts", "sentences": [
            {"text": "The slewing gearbox failed on 9 December.", "facts": ["N1"]},
            {"text": "Standby was charged at AED 4,200 a day.", "facts": ["N2"]},
            {"text": "Two crews stood by for three days.", "facts": ["N3"]},
        ]}],
        "facts": [
            {"key": "N1", "statement": "Gearbox failed", "source": "R1", "quote": "slewing gearbox failed on 9 December"},
            {"key": "N2", "statement": "Standby rate", "source": "R1", "quote": "Standby charges were AED 4,200 per day"},
            {"key": "N3", "statement": "Standby", "source": "R2", "quote": "Two lifting crews were on standby for 3 days"},
        ],
    })
    draft = Draft.objects.create(project=site.event.project, kind="claim", event=site.event, author=user)
    write_version(str(draft.pk))
    return approved(user, publish(user, draft))


def approved(user, publication):
    """Approve every internal fact the published version uses, as the author does in the popup."""
    from drafting.approval import approval_needed, approve

    approve(user, publication.version, [f["key"] for f in approval_needed(publication.version)["facts"]], [])
    return publication


def links(reader):
    """(page, target page) for every jump in the PDF, and any placeholder left unconverted."""
    found, leftover = [], []
    for number, page in enumerate(reader.pages):
        for annotation in page.get("/Annots") or []:
            annotation = annotation.get_object()
            if "/Dest" in annotation:
                target = annotation["/Dest"][0].get_object()
                found.append((number, next(i for i, p in enumerate(reader.pages) if p.get_object() == target)))
            elif "threadline://" in str(annotation.get("/A", {}).get("/URI", "")):
                leftover.append(annotation)
    return found, leftover


def text_of(reader, page):
    return " ".join((reader.pages[page].extract_text() or "").split())


def test_each_fact_jumps_to_the_page_holding_its_words_and_back(published, colleague):
    response = api_client(colleague).get(f"/api/projects/{published.project_id}/published/{published.pk}/download/")
    assert response.status_code == 200 and response["Content-Type"] == "application/pdf"
    assert 'filename="Claim TC-1 breakdown - published version 1.pdf"' in response["Content-Disposition"]
    reader = PdfReader(BytesIO(response.content))
    jumps, leftover = links(reader)
    assert not leftover
    claim_pages = [n for n in range(len(reader.pages)) if "Appendix index" in text_of(reader, n) or n == 0]
    from_claim = [(src, dst) for src, dst in jumps if src in claim_pages]
    targets = {text_of(reader, dst).split(" ")[0]: dst for _, dst in from_claim}
    # The standby rate jumps to the hire report's second page, inside Appendix A.
    rate_page = next(dst for _, dst in from_claim if "Standby charges were AED 4,200" in text_of(reader, dst))
    assert "page one" not in text_of(reader, rate_page)
    assert any("Appendix B" in text_of(reader, dst) for _, dst in from_claim)  # The internal email's cover.
    # Each appendix cover jumps back to the claim page that cites it.
    back = [(src, dst) for src, dst in jumps if src not in claim_pages]
    assert back and all(dst == 0 for _, dst in back)
    assert targets


def test_files_that_cant_become_pages_are_listed_and_provided_separately(published, user):
    manifest = api_client(user).get(f"/api/projects/{published.project_id}/published/{published.pk}/download/manifest/").json()
    assert [a["letter"] for a in manifest["appendices"]] == ["A", "B"]
    assert manifest["appendices"][0]["separate"][0]["filename"] == "Rates.xlsx"
    reader = PdfReader(BytesIO(api_client(user).get(f"/api/projects/{published.project_id}/published/{published.pk}/download/").content))
    index = next(n for n in range(len(reader.pages)) if "Appendix index" in text_of(reader, n))
    assert "Rates.xlsx" in text_of(reader, index)


def test_the_word_copy_keeps_the_text_and_appendix_references(published, user):
    response = api_client(user).get(f"/api/projects/{published.project_id}/published/{published.pk}/download/?type=docx")
    document = Document(BytesIO(response.content))
    text = "\n".join(p.text for p in document.paragraphs)
    assert "The slewing gearbox failed on 9 December. [Appendix A]" in text
    assert document.tables[0].rows[2].cells[0].text == "B"


def test_the_download_is_always_the_latest_published_version(published, user, site, script):
    draft = published.draft
    script.provider = Script({"replacements": {}, "additions": [{"after": "S3", "sentences": [{"text": "A later sentence.", "facts": []}]}], "facts": []})
    from drafting.services import add_comment

    add_comment(user, draft, "Add a closing line.")
    write_version(str(draft.pk))
    second = approved(user, publish(user, draft))
    response = api_client(user).get(f"/api/projects/{published.project_id}/published/{published.pk}/download/")
    reader = PdfReader(BytesIO(response.content))
    assert "A later sentence." in text_of(reader, 0) and second.number == 2


def test_responses_arent_downloaded(site, user, script):
    script.provider = Script({"title": "Re", "sections": [{"heading": "", "sentences": [{"text": "Noted.", "facts": []}]}], "facts": []})
    draft = Draft.objects.create(project=site.event.project, kind="response", item=site.external, author=user)
    write_version(str(draft.pk))
    publication = publish(user, draft)
    assert api_client(user).get(f"/api/projects/{draft.project_id}/published/{publication.pk}/download/").status_code == 400
