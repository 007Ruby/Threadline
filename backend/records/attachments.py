"""Keep an email's attachments and read the text in them.

PDFs are read from their text layer. Pages without one (scans) are rendered to images and read by the AI, up to
OCR_MAX_PAGES per file. Plain text files are decoded, and images are read like a scanned page. Reading never stops
an email from being stored: a file that can't be read is kept with a note saying so.
"""
import hashlib
import io
import logging
import struct
import zlib

from django.conf import settings
from django.core.files.base import ContentFile

from core.ai import AINotConfigured, AIServiceError, get_provider
from records.models import Attachment

logger = logging.getLogger(__name__)

# A page with less text than this is treated as a scan.
MIN_PAGE_CHARS = 40
# Rendering at twice the PDF's size gives the AI enough detail to read small print.
RENDER_SCALE = 2
OCR_INSTRUCTIONS = (
    "This is a page from a construction contract letter or document. Write out all of its text exactly as it "
    "appears, keeping line breaks and numbers. Don't summarise or add anything. If there is no text, reply with nothing."
)
IMAGE_TYPES = {"image/png", "image/jpeg"}


def _provider():
    try:
        return get_provider()
    except AINotConfigured:
        return None


def _read_scan(image, provider, mime="image/png"):
    if provider is None:
        return ""
    try:
        return provider.read_image(image, OCR_INSTRUCTIONS, mime).strip()
    except AIServiceError:
        logger.warning("Couldn't read a scanned page")
        return ""


def _png(bitmap):
    """Encode a rendered page as PNG with the standard library, so no imaging package is needed."""
    width, height, stride = bitmap.width, bitmap.height, bitmap.stride
    raw, buffer = bytearray(), bytes(bitmap.buffer)
    channels = len(bitmap.mode)  # "BGR" or "BGRA"
    for row in range(height):
        line = buffer[row * stride : row * stride + width * channels]
        raw.append(0)
        for x in range(0, len(line), channels):
            raw += bytes((line[x + 2], line[x + 1], line[x]))  # BGR to RGB
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b"")


def _read_pdf(data, provider):
    """Text per page from the text layer, falling back to the AI for pages that look scanned."""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    texts, layer_pages, scanned_pages = [], 0, 0
    document = None
    for index, page in enumerate(reader.pages):
        text = (page.extract_text() or "").strip()
        if len(text) >= MIN_PAGE_CHARS:
            layer_pages += 1
        elif scanned_pages < settings.OCR_MAX_PAGES:
            import pypdfium2 as pdfium

            document = document or pdfium.PdfDocument(data)
            read = _read_scan(_png(document[index].render(scale=RENDER_SCALE, rev_byteorder=False)), provider)
            if read:
                text, scanned_pages = read, scanned_pages + 1
        texts.append(text)
    if layer_pages and scanned_pages:
        source = Attachment.TextSource.MIXED
    elif scanned_pages:
        source = Attachment.TextSource.OCR
    elif any(texts):
        source = Attachment.TextSource.TEXT
    else:
        source = Attachment.TextSource.NONE
    text = "\n\n".join(f"[Page {number}]\n{text}" for number, text in enumerate(texts, start=1) if text)
    return text, source, len(texts)


def read_text(filename, content_type, data, provider=None):
    """(text, text_source, pages) for one file."""
    if len(data) > settings.ATTACHMENT_READ_MAX_BYTES:
        return "", Attachment.TextSource.TOO_LARGE, 0
    name = filename.lower()
    try:
        if content_type == "application/pdf" or name.endswith(".pdf"):
            return _read_pdf(data, provider)
        if content_type.startswith("text/") or name.endswith((".txt", ".csv")):
            text = data.decode("utf-8", errors="replace").strip()
            return text, Attachment.TextSource.TEXT if text else Attachment.TextSource.NONE, 1
        if content_type in IMAGE_TYPES or name.endswith((".png", ".jpg", ".jpeg")):
            mime = "image/png" if name.endswith(".png") or content_type == "image/png" else "image/jpeg"
            text = _read_scan(data, provider, mime)
            return text, Attachment.TextSource.OCR if text else Attachment.TextSource.NONE, 1
    except Exception:
        # A damaged or unusual file: keep it, unread.
        logger.exception("Couldn't read attachment %s", filename)
        return "", Attachment.TextSource.NONE, 0
    return "", Attachment.TextSource.UNSUPPORTED, 0


def store_attachments(item, files):
    """Save each file as it arrived, then read its text. Returns the saved attachments."""
    provider = _provider() if files else None
    saved = []
    for filename, content_type, data in files:
        text, source, pages = read_text(filename, content_type or "", data, provider)
        attachment = Attachment(
            item=item, filename=filename[:500], content_type=(content_type or "")[:100], size=len(data),
            sha256=hashlib.sha256(data).hexdigest(), text=text, text_source=source, pages=pages,
        )
        attachment.file.save(filename[-150:] or "attachment", ContentFile(data), save=False)
        attachment.save()
        saved.append(attachment)
    return saved


def item_text(item, limit=None):
    """An item's own text followed by its attachments' text, for the AI to read."""
    parts = [item.body]
    for attachment in item.attachments.all():
        if attachment.text:
            parts.append(f"--- Attachment: {attachment.filename} ---\n{attachment.text}")
    text = "\n\n".join(part for part in parts if part)
    return text[:limit] if limit else text
