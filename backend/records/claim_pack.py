"""Build a claim pack for an event: its latest published claim as a Word document, with numbered appendices, in a zip.

Only a published claim is exported, because the pack goes outside the project and a published version is fixed and
checked: every record it cites is shared, and nothing was copied from anyone's private records. Each cited record
becomes a numbered appendix in date order, with its attachments as they arrived, and the claim's [S1]-style
citations become appendix numbers.
"""
import io
import logging
import re
import zipfile

from django.utils import timezone
from docx import Document
from docx.shared import Pt

from audit.services import record_audit
from contracts.search import contract_strategy
from core.ai import AINotConfigured, AIServiceError, get_provider
from records.drafts import CITE, latest_claim
from records.models import Item
from records.visibility import shared_items

logger = logging.getLogger(__name__)

MAX_PASSAGE_CHARS = 1200


class NoPublishedClaim(ValueError):
    """There's nothing to export until a claim is published to the event."""


def _safe(name, limit=80):
    """A name that's safe as one file in a zip on any computer: no folders, no odd characters."""
    cleaned = re.sub(r"[^\w\s.\-]", "", name or "", flags=re.UNICODE).strip().strip(".")
    return re.sub(r"\s+", " ", cleaned)[:limit] or "record"


def _appendices(version):
    """The claim's cited records that are still shared, in date order, numbered from 01, with the key each was cited by."""
    shared = set(shared_items(version.item.project).values_list("pk", flat=True))
    by_id = {str(item.pk): item for item in Item.objects.filter(pk__in=list(version.source_keys.values()))}
    cited = [(key, by_id[item_id]) for key, item_id in version.source_keys.items() if item_id in by_id and by_id[item_id].pk in shared]
    cited.sort(key=lambda pair: (pair[1].occurred_at, pair[1].created_at))
    return [(f"{number:02d}", key, item) for number, (key, item) in enumerate(cited, start=1)]


def _sender(item):
    email = getattr(item, "email", None)
    if email is None:
        return ""
    people = email.from_to_cc or {}
    to = people.get("to") or []
    return f"From: {people.get('from', '')}\nTo: {', '.join(to) if isinstance(to, list) else to}\n"


def _record_file(item):
    return (
        f"{item.title}\nDate: {item.occurred_at:%d %B %Y %H:%M}\nType: {item.get_type_display()}\n{_sender(item)}"
        f"References: {', '.join(item.references) or 'none'}\n\n{item.body}\n"
    )


def _narrative(body, labels):
    """The claim's Markdown as (heading, paragraphs) sections, with [S1]-style keys turned into appendix numbers."""
    text = CITE.sub(lambda m: f"[Appendix {labels[m.group(1)]}]" if m.group(1) in labels else "", body)
    sections, heading, paragraphs = [], "", []
    for block in re.split(r"\n\s*\n", text):
        block = block.strip()
        if not block:
            continue
        if block.startswith("#"):
            if heading or paragraphs:
                sections.append((heading, paragraphs))
            first, _, rest = block.partition("\n")
            heading, paragraphs = first.lstrip("#").strip(), [rest.strip()] if rest.strip() else []
        else:
            paragraphs.append(re.sub(r"\*\*|__", "", block))
    if heading or paragraphs:
        sections.append((heading, paragraphs))
    return sections


def _table(document, headings, rows):
    table = document.add_table(rows=1, cols=len(headings))
    table.style = "Light Grid Accent 1"
    for cell, heading in zip(table.rows[0].cells, headings):
        cell.text = heading
    for row in rows:
        for cell, value in zip(table.add_row().cells, row):
            cell.text = value
    return table


def _claim_document(event, version, appendices, facts, passages, check, files):
    document = Document()
    document.styles["Normal"].font.size = Pt(11)
    document.add_heading(version.item.title, level=0)
    who = (version.published_by.display_name or version.published_by.username) if version.published_by else ""
    document.add_paragraph(f"{event.project.name} · version {version.version}, published {version.issued_at:%d %B %Y} by {who}")

    document.add_heading("1. Claim", level=1)
    labels = {key: label for label, key, _ in appendices}
    for heading, paragraphs in _narrative(version.body, labels):
        if heading:
            document.add_heading(heading, level=2)
        for paragraph in paragraphs:
            document.add_paragraph(paragraph)

    document.add_heading("2. Contractual basis", level=1)
    if not passages:
        document.add_paragraph("No contract passages were found. Upload the contract to cite clauses here.")
    for passage in passages:
        document.add_heading(f"{passage.part}, {passage.heading}", level=3)
        document.add_paragraph(passage.text[:MAX_PASSAGE_CHARS])

    document.add_heading("3. Chronology", level=1)
    _table(document, ["Date", "Record", "Appendix"],
           [(f"{item.occurred_at:%d %b %Y}", item.title, label) for label, _, item in appendices])

    document.add_heading("4. Confirmed facts", level=1)
    if facts:
        source = {item.pk: label for label, _, item in appendices}
        _table(document, ["Fact", "Value", "Appendix"], [(fact.label, fact.value, source.get(fact.item_id, "")) for fact in facts])
    else:
        document.add_paragraph("No confirmed facts come from the cited records. Confirm them on the event's fact sheet.")

    if check and check.needs:
        gaps = [need for need in check.needs if need["status"] != "on_file"]
        document.add_heading("5. Evidence still to gather", level=1)
        for need in gaps:
            document.add_paragraph(f"{need['need']}: {need['why']}", style="List Bullet")
        if not gaps:
            document.add_paragraph("The last evidence check found no gaps.")

    document.add_heading("Appendix index", level=1)
    _table(document, ["Appendix", "Record", "Files"],
           [(label, item.title, "; ".join(files.get(label, [])) or "—") for label, _, item in appendices])
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def build_claim_pack(actor, event):
    """Return (zip bytes, file name) for the latest published claim, and record the export in the audit history."""
    version = latest_claim(event)
    if version is None:
        raise NoPublishedClaim("Publish a claim to this event first. Only a published claim can be exported.")
    appendices = _appendices(version)
    cited = {item.pk for _, _, item in appendices}
    facts = [f for f in event.facts.filter(status="confirmed").order_by("kind", "value_date", "created_at") if f.item_id in cited]
    check = event.evidence_checks.order_by("-created_at").first()
    passages = []
    try:
        provider = get_provider()
        passages = contract_strategy(provider).passages(event.project, f"claim entitlement notice {event.title} {event.description}")
    except (AINotConfigured, AIServiceError):
        logger.warning("Claim pack for event %s exported without contract passages", event.pk)

    buffer, files = io.BytesIO(), {}
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as pack:
        for label, _, item in appendices:
            pack.writestr(f"appendices/Appendix {label} - {_safe(item.title)}.txt", _record_file(item))
            for letter, attachment in zip("abcdefghijklmnopqrstuvwxyz", item.attachments.all()):
                if not attachment.file:
                    continue
                name = f"Appendix {label}{letter} - {_safe(attachment.filename, 120)}"
                with attachment.file.open("rb") as original:
                    pack.writestr(f"appendices/{name}", original.read())
                files.setdefault(label, []).append(name)
        pack.writestr("claim.docx", _claim_document(event, version, appendices, facts, passages, check, files))
    record_audit(actor, "event.claim_pack_exported", event, version=version.version, appendices=len(appendices), facts=len(facts))
    return buffer.getvalue(), f"Claim pack - {_safe(version.item.title)}.zip"
