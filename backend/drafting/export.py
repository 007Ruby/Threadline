"""Download claim: one claim, as a PDF with appendices or as a Word file with the same text.

What becomes an appendix:
- each email exchanged with the other side that the claim cites, with its attachments;
- files on internal emails or notes that the author picked in the approval popup, such as site photos.
Internal emails and notes typed into Threadline are never cited, indexed or attached, even though the claim may
use what they say. The contract is cited by clause number in the text and never attached.

Citations read "(Appendix A, page 4)", once per appendix in a sentence, and jump to the page holding the first
cited fact's quoted words. Page numbers aren't known until every page exists, so the claim is drawn with
placeholder links (threadline://fact/F1) that become jumps once the pages are joined.

Only the latest published version is exported, with the files approved for that version.
"""
import re
from dataclasses import dataclass, field
from io import BytesIO
from xml.sax.saxutils import escape

from docx import Document
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, NameObject
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from records.models import Attachment, Item

PICTURE_TYPES = {"image/png", "image/jpeg", "image/gif"}
LINK = re.compile(r"^threadline://fact/(\w+)$")
MAX_PASSES = 3  # Page numbers in the claim can shift its own length; it settles within a pass or two.

STYLES = getSampleStyleSheet()
BODY = ParagraphStyle("body", parent=STYLES["BodyText"], fontSize=10.5, leading=15)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8.5, leading=11)
TITLE = ParagraphStyle("title", parent=STYLES["Title"], fontSize=18, leading=22, alignment=0)
HEADING = ParagraphStyle("heading", parent=STYLES["Heading2"], fontSize=12.5, spaceBefore=10)


@dataclass
class Appendix:
    letter: str
    title: str
    date: object
    item: Item | None = None  # An email exchanged with the other side, with all its attachments.
    file: Attachment | None = None  # Or one picked file from an internal record.
    pdf: bytes = b""
    pages: list = field(default_factory=list)  # Plain text of each page, to find quotes.
    separate: list = field(default_factory=list)  # Files that can't become pages, downloaded separately.
    start: int = 0  # First page in the final PDF, counted from 0.


def _letter(index):
    letters = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        letters = chr(65 + rest) + letters
    return letters


def _flat(text):
    return re.sub(r"\s+", " ", text or "").strip().lower()


def latest(publication):
    return publication.draft.publications.order_by("-number").first()


def _citable(fact):
    """Only a record shared with the other side is cited. Internal records, clauses and comments never are."""
    return bool(fact and fact.get("item_id") and not fact.get("internal"))


def _picked_files(publication):
    approval = getattr(publication.version, "internal_approval", None) if publication.version_id else None
    ids = list(approval.appendix_files) if approval else []
    return list(Attachment.objects.filter(pk__in=ids).order_by("filename")) if ids else []


def appendices(publication):
    """The cited external emails, in the order the claim first cites them, then the picked files."""
    order = []
    for section in publication.content.get("sections", []):
        for sentence in section["sentences"]:
            for key in sentence["facts"]:
                fact = publication.facts.get(key)
                if _citable(fact) and fact["item_id"] not in order:
                    order.append(fact["item_id"])
    items = {str(i.pk): i for i in Item.objects.filter(pk__in=order).select_related("email").prefetch_related("attachments")}
    result = []
    for item_id in [i for i in order if i in items]:
        item = items[item_id]
        appendix = Appendix(_letter(len(result)), item.title, item.occurred_at, item=item)
        appendix.separate = [a for a in item.attachments.all() if not _becomes_pages(a)]
        result.append(appendix)
    for attachment in _picked_files(publication):
        appendix = Appendix(_letter(len(result)), attachment.filename, attachment.created_at, file=attachment)
        if not _becomes_pages(attachment):
            appendix.separate = [attachment]
        result.append(appendix)
    return result


def _becomes_pages(attachment):
    return attachment.filename.lower().endswith(".pdf") or attachment.content_type in PICTURE_TYPES


def _people(item):
    email = getattr(item, "email", None) if item.type == Item.Type.EMAIL else None
    if email is None:
        return []
    people = email.from_to_cc or {}
    lines = [f"From: {people.get('from', '')}"]
    for label in ("to", "cc"):
        if people.get(label):
            value = people[label]
            lines.append(f"{label.title()}: {', '.join(value) if isinstance(value, list) else value}")
    return lines


def _render(flowables):
    buffer = BytesIO()
    SimpleDocTemplate(buffer, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=18 * mm).build(flowables)
    return buffer.getvalue()


def _paragraphs(text, style=BODY):
    return [Paragraph(escape(part).replace("\n", "<br/>"), style) for part in re.split(r"\n\s*\n", text or "") if part.strip()]


def _file_pages(writer, attachment, appendix):
    """Add a file's pages: a PDF page by page, a picture on a page of its own. Damaged files go separately."""
    try:
        with attachment.file.open("rb") as handle:
            data = handle.read()
        if attachment.filename.lower().endswith(".pdf"):
            writer.append(PdfReader(BytesIO(data)))
        else:
            picture = Image(BytesIO(data))
            scale = min(1.0, (A4[0] - 40 * mm) / picture.imageWidth, (A4[1] - 50 * mm) / picture.imageHeight)
            picture.drawWidth, picture.drawHeight = picture.imageWidth * scale, picture.imageHeight * scale
            writer.append(PdfReader(BytesIO(_render([Paragraph(escape(attachment.filename), SMALL), picture]))))
    except Exception:
        if attachment not in appendix.separate:
            appendix.separate.append(attachment)


def _build_appendix(appendix):
    """A short cover (what it is, its date, who sent and received it), its text, then its files' pages."""
    cover = [
        Paragraph(f"Appendix {appendix.letter}", TITLE),
        Paragraph(escape(appendix.title), HEADING),
        Paragraph(f"{appendix.date:%d %B %Y}", BODY),
    ]
    files = [appendix.file] if appendix.file else []
    if appendix.item:
        cover += [Paragraph(escape(line), SMALL) for line in _people(appendix.item)]
        files = list(appendix.item.attachments.all())
    if appendix.separate:
        cover += [Spacer(1, 6), Paragraph("<b>Provided separately</b> (these files can't be shown as pages)", BODY)]
        cover += [Paragraph(escape(a.filename), SMALL) for a in appendix.separate]
    body = _paragraphs(appendix.item.body) if appendix.item else []
    writer = PdfWriter()
    writer.append(PdfReader(BytesIO(_render(cover + ([Spacer(1, 10)] + body if body else [])))))
    for attachment in files:
        if _becomes_pages(attachment):
            _file_pages(writer, attachment, appendix)
    out = BytesIO()
    writer.write(out)
    appendix.pdf = out.getvalue()
    appendix.pages = [_flat(page.extract_text() or "") for page in PdfReader(BytesIO(appendix.pdf)).pages]


def _target_page(appendix, quote):
    """The appendix page holding the quote's words, or its first page."""
    probe = _flat(quote)[:60]
    for index, text in enumerate(appendix.pages):
        if probe and probe in text:
            return appendix.start + index
    return appendix.start


def citations(sentence, facts, by_item):
    """One (appendix, first fact) per appendix the sentence cites, in order. Internal facts are never cited."""
    found = {}
    for key in sentence["facts"]:
        fact = facts.get(key)
        appendix = by_item.get(fact["item_id"]) if _citable(fact) else None
        if appendix and appendix.letter not in found:
            found[appendix.letter] = (appendix, key)
    return list(found.values())


def _with_citations(text, cited):
    """Put "(Appendix A, page 4)" before the sentence's closing full stop."""
    if not cited:
        return text
    stop = text[-1] if text and text[-1] in ".!?" else ""
    return f"{text[:-1] if stop else text} {'; '.join(cited)}{stop}"


def _claim_flowables(publication, project, by_item, fact_pages, apps):
    title = publication.title or publication.draft.get_kind_display()
    flow = [
        Paragraph(escape(title), TITLE),
        Paragraph(escape(f"{project.name}. Published version {publication.number}, {publication.created_at:%d %B %Y}."), SMALL),
        Spacer(1, 8),
    ]
    for section in publication.content.get("sections", []):
        if section.get("heading"):
            flow.append(Paragraph(escape(section["heading"]), HEADING))
        sentences = []
        for sentence in section["sentences"]:
            links = [
                f'<a href="threadline://fact/{key}" color="#0b63ce">(Appendix {appendix.letter}, page {fact_pages.get(key, appendix.start) + 1})</a>'
                for appendix, key in citations(sentence, publication.facts, by_item)
            ]
            sentences.append(_with_citations(escape(sentence["text"]), links))
        flow.append(Paragraph(" ".join(sentences), BODY))
    if apps:
        flow += [PageBreak(), Paragraph("Appendix index", TITLE)]
        rows = [["", "Document", "Date", "Pages", "Provided separately"]]
        for a in apps:
            pages = len(a.pages)
            rows.append([
                a.letter, Paragraph(escape(a.title), SMALL), f"{a.date:%d %b %Y}",
                f"{a.start + 1}–{a.start + pages}" if pages > 1 else f"{a.start + 1}",
                Paragraph(escape(", ".join(x.filename for x in a.separate)) or "None", SMALL),
            ])
        table = Table(rows, colWidths=[10 * mm, 70 * mm, 24 * mm, 20 * mm, 46 * mm], repeatRows=1)
        table.setStyle(TableStyle([
            ("FONTSIZE", (0, 0), (-1, -1), 8.5), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("LINEBELOW", (0, 0), (-1, 0), 0.5, "#888888"), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        flow.append(table)
    return flow


def _point_links(writer, fact_pages):
    """Turn each placeholder link into a jump to the page holding that fact's words."""
    for page in writer.pages:
        for annotation in page.get("/Annots") or []:
            annotation = annotation.get_object()
            match = LINK.match(str(annotation.get("/A", {}).get("/URI", "")))
            if not match or match.group(1) not in fact_pages:
                continue
            del annotation["/A"]
            annotation[NameObject("/Dest")] = ArrayObject([writer.pages[fact_pages[match.group(1)]].indirect_reference, NameObject("/Fit")])


def _number_pages(writer, title):
    """Stamp "page n of N" on every page, files included, so "page 5" in the claim can be found on paper too."""
    total = len(writer.pages)
    for number, page in enumerate(writer.pages, start=1):
        width, height = float(page.mediabox.width), float(page.mediabox.height)
        buffer = BytesIO()
        stamp = canvas.Canvas(buffer, pagesize=(width, height))
        stamp.setFont("Helvetica", 7.5)
        stamp.setFillGray(0.35)
        stamp.drawRightString(width - 12 * mm, 7 * mm, f"{title[:70]}  ·  page {number} of {total}")
        stamp.save()
        page.merge_page(PdfReader(BytesIO(buffer.getvalue())).pages[0])


def build_pdf(publication):
    publication = latest(publication)
    project = publication.project
    apps = appendices(publication)
    for appendix in apps:
        _build_appendix(appendix)
    by_item = {str(a.item.pk): a for a in apps if a.item}
    cited = {
        key: by_item[fact["item_id"]] for key, fact in publication.facts.items()
        if _citable(fact) and fact["item_id"] in by_item
    }
    # Lay out the claim, then the appendices after it; repeat if page numbers changed the claim's length.
    claim_pages, claim_pdf, fact_pages = 1, b"", {}
    for _ in range(MAX_PASSES):
        offset = claim_pages
        for appendix in apps:
            appendix.start = offset
            offset += len(appendix.pages)
        fact_pages = {key: _target_page(a, publication.facts[key]["quote"]) for key, a in cited.items()}
        claim_pdf = _render(_claim_flowables(publication, project, by_item, fact_pages, apps))
        count = len(PdfReader(BytesIO(claim_pdf)).pages)
        if count == claim_pages:
            break
        claim_pages = count
    writer = PdfWriter()
    writer.append(PdfReader(BytesIO(claim_pdf)))
    for appendix in apps:
        writer.append(PdfReader(BytesIO(appendix.pdf)))
    _point_links(writer, fact_pages)
    _number_pages(writer, publication.title)
    writer.add_metadata({"/Title": publication.title, "/Producer": "Threadline"})
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


def build_docx(publication):
    """The same claim as a Word file, citing "(Appendix A)" and listing the appendices."""
    publication = latest(publication)
    apps = appendices(publication)
    by_item = {str(a.item.pk): a for a in apps if a.item}
    document = Document()
    document.add_heading(publication.title or publication.draft.get_kind_display(), level=1)
    document.add_paragraph(f"{publication.project.name}. Published version {publication.number}, {publication.created_at:%d %B %Y}.")
    for section in publication.content.get("sections", []):
        if section.get("heading"):
            document.add_heading(section["heading"], level=2)
        texts = [
            _with_citations(s["text"], [f"(Appendix {a.letter})" for a, _ in citations(s, publication.facts, by_item)])
            for s in section["sentences"]
        ]
        document.add_paragraph(" ".join(texts))
    if apps:
        document.add_heading("Appendix index", level=2)
        table = document.add_table(rows=1, cols=4)
        for cell, text in zip(table.rows[0].cells, ["", "Document", "Date", "Provided separately"]):
            cell.text = text
        for appendix in apps:
            row = table.add_row().cells
            row[0].text, row[1].text, row[2].text = appendix.letter, appendix.title, f"{appendix.date:%d %b %Y}"
            row[3].text = ", ".join(a.filename for a in appendix.separate)
    out = BytesIO()
    document.save(out)
    return out.getvalue()


def manifest(publication):
    """The appendices and the files provided separately, for the download screen."""
    publication = latest(publication)
    result = []
    for a in appendices(publication):
        owner = a.item or (a.file.item if a.file else None)
        result.append({
            "letter": a.letter, "title": a.title, "item_id": str(owner.pk) if owner else None,
            "separate": [{"id": str(x.pk), "filename": x.filename} for x in a.separate],
        })
    return {"publication": {"id": str(publication.pk), "number": publication.number}, "appendices": result}


def plain_text(content):
    """The text as the author pastes it into an email or letter: headings, then each section's sentences."""
    parts = []
    for section in content.get("sections", []):
        body = " ".join(s["text"] for s in section["sentences"])
        parts.append(f"{section['heading']}\n{body}" if section.get("heading") else body)
    return "\n\n".join(parts)
def file_name(publication, extension):
    publication = latest(publication)
    title = (publication.title or "Claim").replace("—", "-").replace("–", "-")
    safe = re.sub(r"\s+", " ", re.sub(r"[^\w .-]+", "", title)).strip()[:80] or "Claim"
    return f"{safe} - published version {publication.number}.{extension}"
