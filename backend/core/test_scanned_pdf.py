import io

import pypdfium2
from pypdf import PdfReader

from core.scanned_pdf import scanned_pdf


def test_a_scanned_pdf_has_pictures_of_its_pages_and_no_text_layer():
    data = scanned_pdf([["Pumping log", "Day 1: 48 hours"], ["Total: 1,008 pump hours"]])
    reader = PdfReader(io.BytesIO(data))
    assert len(reader.pages) == 2 and all(page.extract_text().strip() == "" for page in reader.pages)
    # The pages still show the text as ink, so a reader of images can read it.
    bitmap = pypdfium2.PdfDocument(data)[0].render(scale=1, rev_byteorder=False)
    assert sum(1 for value in bytes(bitmap.buffer)[::3] if value < 128) > 100
