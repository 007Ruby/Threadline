"""A manager uploads a contract, checks what was read, and only then is it used."""
import io
from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from conftest import api_client
from contracts.ingest import UnreadablePdf, read_contract
from contracts.models import ContractDocumentVersion
from contracts.search import current_chunks
from contracts.services import ingest_contract
from core.simple_pdf import simple_pdf
from projects.models import ProjectMembership

FIXTURE = (Path(__file__).parent / "fixtures" / "sama_buildco_contract.pdf").read_bytes()
FILLER = "and the Contractor shall comply with every requirement of this clause at its own cost and risk throughout the Works."


def send(api, project, data, name="contract.pdf"):
    return api.post(f"/api/projects/{project.pk}/contract/upload/", {"file": SimpleUploadedFile(name, data)}, format="multipart")


def decide(api, project, version, action):
    return api.post(f"/api/projects/{project.pk}/contract/uploads/{version}/{action}/", {}, format="json")


def refs(parts):
    return {part.name: [ref for chunk in part.chunks for ref in chunk.clause_refs] for part in parts}


def test_an_upload_is_shown_before_its_used(manager_api, project):
    found = send(manager_api, project, FIXTURE).json()
    assert found["clauses"] == 185 and found["pages"] == 30 and found["warnings"] == [] and not found["replaces"]
    assert found["parts"][1]["name"] == "Part I \u2014 General Conditions of Contract" and found["parts"][1]["first"][0].startswith("1.1")
    assert not current_chunks(project).exists()  # Nothing uses it yet.
    assert manager_api.get(f"/api/projects/{project.pk}/contract/").json()["to_check"]["id"] == found["id"]
    assert decide(manager_api, project, found["id"], "use").status_code == 204
    assert current_chunks(project).filter(clause_refs__contains=["20.1"]).exists()
    assert manager_api.get(f"/api/projects/{project.pk}/contract/").json()["to_check"] is None
    assert decide(manager_api, project, found["id"], "use").status_code == 400  # Only once.


def test_a_new_one_replaces_the_last_only_once_its_checked(manager_api, project, user):
    first = ingest_contract(user, project, FIXTURE, "SAMA contract")
    text = [["PART I", "GENERAL CONDITIONS"], [f"14.{n} Payment rule. {FILLER}" for n in range(1, 6)]]
    found = send(manager_api, project, simple_pdf([text[0] + text[1]])).json()
    first.refresh_from_db()
    assert found["replaces"] and first.processing_status == "ready"
    decide(manager_api, project, found["id"], "use")
    first.refresh_from_db()
    assert first.processing_status == "superseded" and current_chunks(project).count() == 5


def test_an_upload_can_be_removed(manager_api, project):
    found = send(manager_api, project, FIXTURE).json()
    assert decide(manager_api, project, found["id"], "discard").status_code == 204
    assert not ContractDocumentVersion.objects.exists()


def test_uploading_again_replaces_the_one_waiting(manager_api, project):
    send(manager_api, project, FIXTURE)
    send(manager_api, project, FIXTURE)
    assert ContractDocumentVersion.objects.filter(processing_status="checking").count() == 1


def test_only_a_manager_can_upload_or_see_one_waiting(manager_api, project, colleague):
    found = send(manager_api, project, FIXTURE).json()
    ProjectMembership.objects.create(project=project, user=colleague)
    member = api_client(colleague)
    assert send(member, project, FIXTURE).status_code == 403 and decide(member, project, found["id"], "use").status_code == 403
    assert member.get(f"/api/projects/{project.pk}/contract/").json()["to_check"] is None


def test_the_same_file_isnt_added_twice(manager_api, project, user):
    ingest_contract(user, project, FIXTURE, "SAMA contract")
    assert send(manager_api, project, FIXTURE).json()["file"] == "This is the contract you're already using."


@pytest.mark.parametrize(("data", "says"), [
    (simple_pdf([[], []]), "scanned"), (b"%PDF-1.4 broken", "couldn't be opened"), (b"just some words", "isn't a PDF or a Word"), (b"PK\x03\x04nonsense", "isn't a PDF or a Word"),
])
def test_a_file_that_cant_be_read_says_why(manager_api, project, data, says):
    response = send(manager_api, project, data)
    assert response.status_code == 400 and says in response.json()["file"]


# Layouts other than the usual one ----------------------------------------------------------------------------------

def test_a_contract_without_the_usual_headings_is_still_read():
    lines = ["Subcontract for the Works at Plot 9", "General Conditions", "1. Definitions", f"1.1 Works means the building works {FILLER}", "2. Payment",
             f"2.1 Applications. The Contractor shall apply monthly {FILLER}", f"2.2 Certificates. The Engineer shall certify within 21 days {FILLER}",
             "5 Business Days after that, the Employer shall reply.", "Special Conditions", f"2.2 Certificates. Replace 21 days with 28 days {FILLER}"]
    parts, report = read_contract(simple_pdf([lines]))
    assert refs(parts) == {"Contract": [], "General Conditions": ["1", "1.1", "2", "2.1", "2.2"], "Special Conditions": ["2.2"]}
    assert report.left_out == 0 and "5 Business Days after that" in parts[1].chunks[-1].text


def test_deeper_numbers_stay_with_their_clause():
    lines = [f"14.7 Payment. The Employer shall pay {FILLER}", "14.7.1 the advance payment within 21 days;", "14.7.2 each amount certified within 56 days."]
    [part], _ = read_contract(simple_pdf([lines]))
    assert len(part.chunks) == 1 and "within 56 days" in part.chunks[0].text


def test_missing_clauses_and_blank_pages_are_pointed_out():
    lines = ["PART I", "GENERAL CONDITIONS", *[f"14.{n} Payment rule. {FILLER}" for n in (1, 2, 3, 5, 6)]]
    _, report = read_contract(simple_pdf([lines, []]))
    assert report.missing == ["14.4 in Part I \u2014 General Conditions"] and report.thin_pages == [2]
    assert "Page 2 had almost no text" in report.warnings[0] and "14.4" in report.warnings[1]


def numbered_docx():
    """A Word contract whose clause numbers are Word's own, so they aren't in its text."""
    document = Document()
    root = document.part.numbering_part.element
    abstract = OxmlElement("w:abstractNum")
    abstract.set(qn("w:abstractNumId"), "90")
    for level, text in enumerate(("%1.", "%1.%2")):
        lvl = OxmlElement("w:lvl")
        lvl.set(qn("w:ilvl"), str(level))
        for tag, value in (("w:start", "1"), ("w:numFmt", "decimal"), ("w:lvlText", text)):
            child = OxmlElement(tag)
            child.set(qn("w:val"), value)
            lvl.append(child)
        abstract.append(lvl)
    root.insert(0, abstract)
    number = OxmlElement("w:num")
    number.set(qn("w:numId"), "90")
    source = OxmlElement("w:abstractNumId")
    source.set(qn("w:val"), "90")
    number.append(source)
    root.append(number)

    def add(text, level):
        paragraph = document.add_paragraph(text)
        properties = paragraph._p.get_or_add_pPr().get_or_add_numPr()
        properties.get_or_add_ilvl().val, properties.get_or_add_numId().val = level, 90

    document.add_heading("Conditions of Contract", 1)
    add("Definitions", 0)
    add(f"Works. The building works {FILLER}", 1)
    add("Claims", 0)
    add(f"Notice. The Contractor shall give notice within 28 days {FILLER}", 1)
    add(f"Details. The Contractor shall send its claim {FILLER}", 1)
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text, table.cell(0, 1).text = "Defects period", "365 days"
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def test_a_word_contract_keeps_the_numbers_word_works_out(manager_api, project):
    parts, _ = read_contract(numbered_docx())
    assert refs(parts) == {"Conditions of Contract": ["1", "1.1", "2", "2.1", "2.2"]}
    assert parts[0].chunks[3].text.startswith("2.1 Notice.") and "Defects period 365 days" in parts[0].chunks[-1].text
    assert send(manager_api, project, numbered_docx(), "contract.docx").status_code == 201


def test_a_file_that_unpacks_into_something_huge_is_refused(monkeypatch):
    monkeypatch.setattr("contracts.word.MAX_UNPACKED", 100)
    with pytest.raises(UnreadablePdf, match="far too large"):
        read_contract(numbered_docx())
