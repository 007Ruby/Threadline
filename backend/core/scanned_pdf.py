"""Write a PDF that is only pictures of pages, like a scan: no text layer, so Threadline must read it as an image.

Each page is first set as text with simple_pdf, drawn to a greyscale picture with pypdfium2, and then stored as an
image. With a real AI provider the picture is genuinely read, which is what the practice seed's scanned log tests.
"""
import zlib

import pypdfium2

from core.simple_pdf import simple_pdf

SCALE = 2  # Twice the page size in pixels, so small print stays legible to the reader.


def _picture(page):
    """A page as (width, height, greyscale bytes), one byte per pixel."""
    bitmap = page.render(scale=SCALE, grayscale=True)
    width, height, stride = bitmap.width, bitmap.height, bitmap.stride
    buffer, channels = bytes(bitmap.buffer), len(bitmap.mode) if bitmap.mode != "L" else 1
    rows = bytearray()
    for row in range(height):
        line = buffer[row * stride: row * stride + width * channels]
        rows += line if channels == 1 else line[::channels]
    return width, height, bytes(rows)


def scanned_pdf(pages):
    """Each page is a list of lines. The result holds the same pages as images only."""
    document = pypdfium2.PdfDocument(simple_pdf(pages))
    pictures = [_picture(document[index]) for index in range(len(document))]
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", None]
    kids = []
    for width, height, pixels in pictures:
        data = zlib.compress(pixels)
        objects.append(
            f"<< /Type /XObject /Subtype /Image /Width {width} /Height {height} /ColorSpace /DeviceGray "
            f"/BitsPerComponent 8 /Filter /FlateDecode /Length {len(data)} >>\nstream\n".encode("latin-1") + data + b"\nendstream"
        )
        image = len(objects)
        draw = b"q 595 0 0 842 0 0 cm /Im1 Do Q"
        objects.append(f"<< /Length {len(draw)} >>\nstream\n".encode("latin-1") + draw + b"\nendstream")
        content = len(objects)
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /XObject << /Im1 {image} 0 R >> >> "
            f"/Contents {content} 0 R >>"
        )
        kids.append(f"{len(objects)} 0 R")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        body = body if isinstance(body, bytes) else body.encode("latin-1")
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{offset:010d} 00000 n \n" for offset in offsets).encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)
