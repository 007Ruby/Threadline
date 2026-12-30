"""Download claim: merged citations that jump to the fact's page, external emails and picked files as appendices,
and internal records never cited, indexed or attached."""
from io import BytesIO

import pytest
from docx import Document
from pypdf import PdfReader
from reportlab.pdfgen import canvas

from conftest import api_client
from drafting.approval import approval_needed, approve
from drafting.conftest import Script
from drafting.models import Draft
from drafting.publishing import publish
from drafting.writer import write_version
from records.attachments import store_attachments

pytestmark = pytest.mark.django_db
PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00"
    b"\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
)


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


def approved(user, publication, files=()):
    """Approve every internal fact the published version uses, as the author does in the popup."""
    approve(user, publication.version, [f["key"] for f in approval_needed(publication.version)["facts"]], files)
    return publication


@pytest.fixture
def published(site, user, script):
    """A claim citing CraneServ's email twice in one sentence, the site team's internal email, and the photo on it."""
    store_attachments(site.external, [("Hire report.pdf", "application/pdf", two_page_pdf()), ("Rates.xlsx", "application/vnd.ms-excel", b"PK")])
    store_attachments(site.internal, [("Standby crews.png", "image/png", PNG)])
    script.provider = Script({
        "title": "Claim: TC-1 breakdown",
        "sections": [{"heading": "Facts", "sentences": [
            {"text": "The slewing gearbox failed on 9 December and standby was charged at AED 4,200 a day.", "facts": ["N1", "N2"]},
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
    publication = publish(user, draft)
    photo = site.internal.attachments.get()
    return approved(user, publication, [str(photo.pk)])


def pdf(user, publication):
    response = api_client(user).get(f"/api/projects/{publication.project_id}/published/{publication.pk}/download/")
    assert response.status_code == 200 and response["Content-Type"] == "application/pdf"
    return PdfReader(BytesIO(response.content))


def text_of(reader, page):
    return " ".join((reader.pages[page].extract_text() or "").split())


def jumps(reader, page):
    found = []
    for annotation in reader.pages[page].get("/Annots") or []:
        annotation = annotation.get_object()
        assert "threadline://" not in str(annotation.get("/A", {}).get("/URI", ""))  # Every placeholder became a jump.
        if "/Dest" in annotation:
            target = annotation["/Dest"][0].get_object()
            found.append(next(i for i, p in enumerate(reader.pages) if p.get_object() == target))
    return found


def test_each_source_is_cited_once_per_sentence_and_jumps_to_the_facts_page(published, colleague):
    reader = pdf(colleague, published)
    claim = text_of(reader, 0)
    assert "AED 4,200 a day (Appendix A, page 3)." in claim  # Two facts from one email: one citation.
    assert claim.count("(Appendix A") == 1
    assert "Two crews stood by for three days." in claim and "Appendix B, page" not in claim  # Internal: no citation.
    [target] = set(jumps(reader, 0))  # A link wrapped over two lines is two areas with one target.
    assert target == 2 and "slewing gearbox failed on 9 December" in text_of(reader, target)


def test_internal_records_are_never_attached_or_indexed_but_picked_files_are(published, user):
    reader = pdf(user, published)
    everything = " ".join(text_of(reader, n) for n in range(len(reader.pages)))
    assert "Two lifting crews were on standby" not in everything  # The internal email's text never leaves.
    assert "TC-1 standby" not in everything  # Nor its subject, in the index or on a cover.
    index = next(n for n in range(len(reader.pages)) if "Appendix index" in text_of(reader, n))
    assert "TC-1 gearbox" in text_of(reader, index) and "Standby crews.png" in text_of(reader, index)
    assert "Cited in the claim" not in everything


def test_files_that_cant_become_pages_are_listed_and_provided_separately(published, user):
    manifest = api_client(user).get(f"/api/projects/{published.project_id}/published/{published.pk}/download/manifest/").json()
    assert [(a["letter"], a["title"]) for a in manifest["appendices"]] == [("A", "TC-1 gearbox"), ("B", "Standby crews.png")]
    assert manifest["appendices"][0]["separate"][0]["filename"] == "Rates.xlsx"


def test_the_word_file_has_the_same_text_and_index(published, user):
    response = api_client(user).get(f"/api/projects/{published.project_id}/published/{published.pk}/download/?type=docx")
    document = Document(BytesIO(response.content))
    text = "\n".join(p.text for p in document.paragraphs)
    assert "charged at AED 4,200 a day (Appendix A)." in text and "Two crews stood by for three days." in text
    assert [row.cells[1].text for row in document.tables[0].rows[1:]] == ["TC-1 gearbox", "Standby crews.png"]


def test_an_unpicked_file_is_never_attached(site, user, published):
    approve(user, published.version, ["F3"], [])  # Approved again, this time with no file picked.
    reader = pdf(user, published)
    index = next(n for n in range(len(reader.pages)) if "Appendix index" in text_of(reader, n))
    assert "Standby crews.png" not in text_of(reader, index)


def test_the_contract_is_cited_by_clause_number_and_never_attached(site, user, script):
    from types import SimpleNamespace

    script.passages = [SimpleNamespace(chunk_id=None, part="General Conditions", heading="20.1 Claims", text="Notice within 28 days.")]
    script.provider = Script({
        "title": "Notice", "sections": [{"heading": "", "sentences": [
            {"text": "Under Sub-Clause 20.1 the Contractor gives notice within 28 days.", "facts": ["N1"]}]}],
        "facts": [{"key": "N1", "statement": "Notice period", "source": "C1", "quote": "Notice within 28 days"}],
    })
    draft = Draft.objects.create(project=site.event.project, kind="claim", event=site.event, author=user)
    write_version(str(draft.pk))
    reader = pdf(user, publish(user, draft, override=True))  # This passage isn't a real clause, so its number is asked about.
    assert len(reader.pages) == 1 and "Sub-Clause 20.1" in text_of(reader, 0) and "Appendix" not in text_of(reader, 0)


def test_the_download_is_always_the_latest_published_version(published, user, script):
    from drafting.services import add_comment

    draft = published.draft
    add_comment(user, draft, "Add a closing line.")
    script.provider = Script({"replacements": {}, "additions": [{"after": "S2", "sentences": [{"text": "A later sentence.", "facts": []}]}], "facts": []})
    write_version(str(draft.pk))
    second = approved(user, publish(user, draft))
    assert "A later sentence." in text_of(pdf(user, published), 0) and second.number == 2


def test_responses_arent_downloaded(site, user, script):
    script.provider = Script({"title": "Re", "sections": [{"heading": "", "sentences": [{"text": "Noted.", "facts": []}]}], "facts": []})
    draft = Draft.objects.create(project=site.event.project, kind="response", item=site.external, author=user)
    write_version(str(draft.pk))
    publication = publish(user, draft)
    assert api_client(user).get(f"/api/projects/{draft.project_id}/published/{publication.pk}/download/").status_code == 400
