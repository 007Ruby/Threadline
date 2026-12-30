"""Read a Word contract as lines of text, with its automatic clause numbers written out.

Word often works out clause numbers itself, so "14.7" isn't in the file's text. It's counted here the way Word counts it.
"""
import io
import re
import zipfile

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

MAX_UNPACKED = 200 * 1024 * 1024  # A small file can unpack into a huge one, on purpose.
MAX_DEPTH = 9


class NotWord(Exception):
    pass


def is_word(data):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as packed:
            if sum(entry.file_size for entry in packed.infolist()) > MAX_UNPACKED:
                raise NotWord("This file unpacks into something far too large to be a contract.")
            return "word/document.xml" in packed.namelist()
    except zipfile.BadZipFile:
        return False


def _letters(number):
    return chr(96 + (number - 1) % 26 + 1) * ((number - 1) // 26 + 1)


def _roman(number):
    pairs = ((100, "c"), (90, "xc"), (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i"))
    said = ""
    for value, letters in pairs:
        while number >= value:
            said, number = said + letters, number - value
    return said


FORMATS = {"lowerLetter": _letters, "upperLetter": lambda n: _letters(n).upper(), "lowerRoman": _roman, "upperRoman": lambda n: _roman(n).upper(),
           "decimalZero": lambda n: f"{n:02d}"}


class Numbers:
    """Counts each list as the paragraphs go by."""

    def __init__(self, document):
        self.levels, self.lists, self.counts = {}, {}, {}
        try:
            root = document.part.numbering_part.element
        except (KeyError, NotImplementedError):
            return
        abstract = {}
        for found in root.findall(qn("w:abstractNum")):
            abstract[found.get(qn("w:abstractNumId"))] = {int(level.get(qn("w:ilvl"))): self._level(level) for level in found.findall(qn("w:lvl"))}
        for number in root.findall(qn("w:num")):
            source = number.find(qn("w:abstractNumId")).get(qn("w:val"))
            self.lists[number.get(qn("w:numId"))], self.levels[source] = source, abstract.get(source, {})

    @staticmethod
    def _level(level):
        value = lambda tag, default: found.get(qn("w:val")) if (found := level.find(qn(tag))) is not None else default  # noqa: E731
        return {"start": int(value("w:start", "1")), "format": value("w:numFmt", "decimal"), "text": value("w:lvlText", "")}

    @staticmethod
    def _place(paragraph):
        """(list, level), set on the paragraph or on its style."""
        style, found, level = paragraph.style, paragraph._p.pPr.numPr if paragraph._p.pPr is not None else None, None
        for _ in range(MAX_DEPTH):
            if found is not None:
                level = found.ilvl.val if found.ilvl is not None and level is None else level
                if found.numId is not None:
                    return str(found.numId.val), level or 0
            if style is None:
                return None
            properties = style.element.pPr if style.element is not None else None
            found, style = (properties.numPr if properties is not None else None), style.base_style
        return None

    def of(self, paragraph):
        place = self._place(paragraph)
        source = self.lists.get(place[0]) if place else None
        levels = self.levels.get(source, {})
        if place is None or place[1] not in levels:
            return ""
        depth, counts = place[1], self.counts.setdefault(source, {})
        counts[depth] = counts.get(depth, levels[depth]["start"] - 1) + 1
        for deeper in [level for level in counts if level > depth]:
            del counts[deeper]
        if levels[depth]["format"] in ("bullet", "none"):
            return ""

        def shown(match):
            level = int(match.group(1)) - 1
            made = FORMATS.get(levels.get(level, {}).get("format"), str)
            return made(counts.get(level, levels.get(level, {}).get("start", 1)))

        return re.sub(r"%(\d)", shown, levels[depth]["text"]).strip()


def read_word(data):
    """Every line in order, tables included. A heading in Word's own top style is marked, so parts can be found."""
    try:
        document = Document(io.BytesIO(data))
    except Exception as error:
        raise NotWord("This Word file couldn't be opened. Save it again in Word, or save it as a PDF.") from error
    numbers, lines, tops = Numbers(document), [], set()
    for block in document.element.body.iterchildren():
        if block.tag == qn("w:p"):
            paragraph = Paragraph(block, document)
            number, text = numbers.of(paragraph), " ".join(paragraph.text.split())
            if not text:
                continue
            name = (paragraph.style.name or "") if paragraph.style is not None else ""
            if name in ("Title", "Heading 1") and not number:
                tops.add(len(lines))
            lines.append(f"{number} {text}".strip())
        elif block.tag == qn("w:tbl"):
            for row in Table(block, document).rows:
                cells = list(dict.fromkeys(" ".join(cell.text.split()) for cell in row.cells))  # A merged cell repeats.
                if any(cells):
                    lines.append(" ".join(cell for cell in cells if cell))
    return lines, tops
