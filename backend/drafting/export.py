"""Download claim: one PDF of the published claim (or RFI) with its appendices, and a Word copy for editing.

The PDF is built in three steps:
1. Each cited record becomes an appendix: a cover page saying where it's cited, its text, then its attachments.
   PDFs are added page by page and pictures get a page each. Other files can't become pages, so they're listed in
   the appendix index and downloaded separately from Threadline.
2. The claim itself is drawn with links on each fact. Link targets aren't known until every page exists, so links
   start as placeholder addresses (threadline://fact/F1, threadline://cite/S3).
3. Once the pages are joined, each placeholder becomes a jump to an exact page: the appendix page that holds the
   fact's quoted words, and back from each appendix to the page that cites it.

Only the latest published version is exported, and only records it still cites (links to unshared records were
removed when it was published).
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

from records.models import Item

PICTURE_TYPES = {"image/png", "image/jpeg", "image/gif"}
LINK = re.compile(r"^threadline://(fact|cite)/(\w+)$")
MAX_PASSES = 3  # Page numbers in the claim can shift its own length; it settles within a pass or two.

STYLES = getSampleStyleSheet()
BODY = ParagraphStyle("body", parent=STYLES["BodyText"], fontSize=10.5, leading=15)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8.5, leading=11)
TITLE = ParagraphStyle("title", parent=STYLES["Title"], fontSize=18, leading=22, alignment=0)
HEADING = ParagraphStyle("heading", parent=STYLES["Heading2"], fontSize=12.5, spaceBefore=10)


@dataclass
class Appendix:
    letter: str
    item: Item
    cited_in: list = field(default_factory=list)  # Sentence ids, in order.
    pdf: bytes = b""
    pages: list = field(default_factory=list)  # Plain text of each page, to find quotes.
    separate: list = field(default_factory=list)  # Attachments that can't become pages.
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


def appendices(publication):
    """One appendix per cited record, lettered in the order the claim first cites them."""
    order = []
    for section in publication.content.get("sections", []):
        for sentence in section["sentences"]:
            for key in sentence["facts"]:
                item_id = publication.facts.get(key, {}).get("item_id")
                if item_id and item_id not in order:
                    order.append(item_id)
    items = {str(i.pk): i for i in Item.objects.filter(pk__in=order).select_related("email").prefetch_related("attachments")}
    result = [Appendix(_letter(n), items[item_id]) for n, item_id in enumerate(i for i in order if i in items)]
    by_item = {str(a.item.pk): a for a in result}
    for section in publication.content.get("sections", []):
        for sentence in section["sentences"]:
            for key in sentence["facts"]:
                appendix = by_item.get(publication.facts.get(key, {}).get("item_id"))
                if appendix and sentence["id"] not in appendix.cited_in:
                    appendix.cited_in.append(sentence["id"])
    for appendix in result:
        appendix.separate = [a for a in appendix.item.attachments.all() if not _becomes_pages(a)]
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


def _build_appendix(appendix, sentence_text):
    """The cover and text pages from reportlab, then the attachments' pages."""
    item = appendix.item
    cover = [
        Paragraph(f"Appendix {appendix.letter}", TITLE),
        Paragraph(escape(item.title), HEADING),
        Paragraph(f"{item.get_type_display()}, {item.occurred_at:%d %B %Y}", BODY),
        *[Paragraph(escape(line), SMALL) for line in _people(item)],
        Spacer(1, 6),
        Paragraph("<b>Cited in the claim</b>", BODY),
        *[
            Paragraph(f'<a href="threadline://cite/{sid}" color="#0b63ce">{escape(sentence_text.get(sid, "")[:120])}</a>', SMALL)
            for sid in appendix.cited_in
        ],
    ]
    if appendix.separate:
        cover += [Spacer(1, 6), Paragraph("<b>Provided separately</b> (these files can't be shown as pages)", BODY)]
        cover += [Paragraph(escape(a.filename), SMALL) for a in appendix.separate]
    body = _paragraphs(item.body)
    writer = PdfWriter()
    writer.append(PdfReader(BytesIO(_render(cover + ([Spacer(1, 10)] + body if body else [])))))
    for attachment in appendix.item.attachments.all():
        if not _becomes_pages(attachment):
            continue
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
        except Exception:  # A damaged file is listed separately rather than breaking the whole download.
            appendix.separate.append(attachment)
    out = BytesIO()
    writer.write(out)
    appendix.pdf = out.getvalue()
    appendix.pages = [_flat(page.extract_text() or "") for page in PdfReader(BytesIO(appendix.pdf)).pages]


def _target_page(appendix, quote):
    """The appendix page holding the quote's words, or its cover."""
    words = _flat(quote)
    probe = words[:60]
    for index, text in enumerate(appendix.pages):
        if probe and probe in text:
            return appendix.start + index
    return appendix.start


def _chip(fact, appendix, page):
    if appendix is not None:
        return f'<super><a href="threadline://fact/{fact}" color="#0b63ce">[{appendix.letter}, p.{page + 1}]</a></super>'
    return ""


def _claim_flowables(publication, project, by_fact, fact_pages, apps):
    title = publication.title or publication.draft.get_kind_display()
    flow = [
        Paragraph(escape(title), TITLE),
        Paragraph(escape(f"{project.name}. Published version {publication.number}, {publication.created_at:%d %B %Y}."), SMALL),
        Spacer(1, 8),
    ]
    for section in publication.content.get("sections", []):
        if section.get("heading"):
            flow.append(Paragraph(escape(section["heading"]), HEADING))
        text = " ".join(
            escape(s["text"]) + "".join(_chip(k, by_fact.get(k), fact_pages.get(k, 0)) for k in s["facts"])
            for s in section["sentences"]
        )
        flow.append(Paragraph(text, BODY))
    flow += [PageBreak(), Paragraph("Appendix index", TITLE)]
    rows = [["", "Record", "Date", "Pages", "Provided separately"]]
    for a in apps:
        pages = len(a.pages)
        rows.append([
            a.letter, Paragraph(escape(a.item.title), SMALL), f"{a.item.occurred_at:%d %b %Y}",
            f"{a.start + 1}–{a.start + pages}" if pages > 1 else f"{a.start + 1}",
            Paragraph(escape(", ".join(x.filename for x in a.separate)) or "None", SMALL),
        ])
    table = Table(rows, colWidths=[10 * mm, 70 * mm, 24 * mm, 20 * mm, 46 * mm], repeatRows=1)
    table.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 8.5), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("LINEBELOW", (0, 0), (-1, 0), 0.5, "#888888"), ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    flow.append(table if apps else Paragraph("The claim cites no records.", BODY))
    return flow


def _sentence_pages(claim_pdf, publication):
    """The claim page each sentence starts on, found by its opening words."""
    pages = [_flat(page.extract_text() or "") for page in PdfReader(BytesIO(claim_pdf)).pages]
    found = {}
    for section in publication.content.get("sections", []):
        for sentence in section["sentences"]:
            probe = _flat(sentence["text"])[:40]
            found[sentence["id"]] = next((i for i, text in enumerate(pages) if probe and probe in text), 0)
    return found


def _point_links(writer, fact_pages, cite_pages):
    """Turn each placeholder link into a jump to its page."""
    for page in writer.pages:
        for annotation in page.get("/Annots") or []:
            annotation = annotation.get_object()
            match = LINK.match(str(annotation.get("/A", {}).get("/URI", "")))
            if not match:
                continue
            kind, key = match.groups()
            target = (fact_pages if kind == "fact" else cite_pages).get(key)
            if target is None:
                continue
            del annotation["/A"]
            annotation[NameObject("/Dest")] = ArrayObject([writer.pages[target].indirect_reference, NameObject("/Fit")])


def _number_pages(writer, title):
    """Stamp "page n of N" on every page, attachments included, so "p.5" in the claim can be found on paper too."""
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
    sentence_text = {s["id"]: s["text"] for sec in publication.content.get("sections", []) for s in sec["sentences"]}
    for appendix in apps:
        _build_appendix(appendix, sentence_text)
    by_item = {str(a.item.pk): a for a in apps}
    by_fact = {k: by_item.get(f.get("item_id")) for k, f in publication.facts.items() if by_item.get(f.get("item_id"))}
    # Lay out the claim, then the appendices after it; repeat if page numbers changed the claim's length.
    claim_pages, claim_pdf = 1, b""
    for _ in range(MAX_PASSES):
        offset = claim_pages
        for appendix in apps:
            appendix.start = offset
            offset += len(appendix.pages)
        fact_pages = {k: _target_page(a, publication.facts[k]["quote"]) for k, a in by_fact.items()}
        claim_pdf = _render(_claim_flowables(publication, project, by_fact, fact_pages, apps))
        count = len(PdfReader(BytesIO(claim_pdf)).pages)
        if count == claim_pages:
            break
        claim_pages = count
    writer = PdfWriter()
    writer.append(PdfReader(BytesIO(claim_pdf)))
    for appendix in apps:
        writer.append(PdfReader(BytesIO(appendix.pdf)))
    _point_links(writer, fact_pages, _sentence_pages(claim_pdf, publication))
    _number_pages(writer, publication.title)
    writer.add_metadata({"/Title": publication.title, "/Producer": "Threadline"})
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


def build_docx(publication):
    """An editable Word copy: the text with appendix references, and the appendix index."""
    publication = latest(publication)
    apps = appendices(publication)
    by_item = {str(a.item.pk): a for a in apps}
    document = Document()
    document.add_heading(publication.title or publication.draft.get_kind_display(), level=1)
    document.add_paragraph(f"{publication.project.name}. Published version {publication.number}, {publication.created_at:%d %B %Y}.")
    for section in publication.content.get("sections", []):
        if section.get("heading"):
            document.add_heading(section["heading"], level=2)
        paragraph = document.add_paragraph()
        for sentence in section["sentences"]:
            paragraph.add_run(sentence["text"])
            letters = sorted({by_item[f["item_id"]].letter for k in sentence["facts"] if (f := publication.facts.get(k)) and f.get("item_id") in by_item})
            if letters:
                paragraph.add_run(f" [Appendix {', '.join(letters)}]").italic = True
            paragraph.add_run(" ")
    if apps:
        document.add_heading("Appendix index", level=2)
        table = document.add_table(rows=1, cols=3)
        for cell, text in zip(table.rows[0].cells, ["", "Record", "Date"]):
            cell.text = text
        for appendix in apps:
            row = table.add_row().cells
            row[0].text, row[1].text, row[2].text = appendix.letter, appendix.item.title, f"{appendix.item.occurred_at:%d %b %Y}"
    out = BytesIO()
    document.save(out)
    return out.getvalue()


def manifest(publication):
    """The appendices and the files provided separately, for the download screen."""
    publication = latest(publication)
    return {
        "publication": {"id": str(publication.pk), "number": publication.number},
        "appendices": [
            {
                "letter": a.letter, "title": a.item.title, "item_id": str(a.item.pk),
                "separate": [{"id": str(x.pk), "filename": x.filename} for x in a.separate],
            }
            for a in appendices(publication)
        ],
    }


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
