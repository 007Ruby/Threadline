"""Turn a contract, as a PDF or a Word file, into parts and clause-sized chunks, and say how well that went.

Parsing is pure: it takes bytes and returns plain data, with no database access, so it's easy to test.
"""
import io
import re
from collections import Counter
from dataclasses import dataclass, field

from pypdf import PdfReader

MAX_CHUNK_CHARS = 2500
# Headings that start a new part, such as "PART II" or "APPENDIX A". Upper case only, to skip sentences.
PART_HEADING = re.compile(r"^(CONTRACT AGREEMENT|PART [IVX]+|APPENDIX [A-Z]|SIGNATURE PAGE)\b")
# "PART II" or "APPENDIX A" on its own takes its title from the lines that follow.
BARE_HEADING = re.compile(r"^(PART [IVX]+|APPENDIX [A-Z])$")
# A sub-clause starts with its number then a title: "20.1 Contractor's Claims", "PC-14.6 / 14.9 Retention"
# or "PC-New2". Table cells such as "11.1)" don't count.
CLAUSE_START = re.compile(r"^(?:PC-)?(?:New\d*\b|\d{1,2}\.\d{1,2}[A-Z]?(?=\s+(?:[A-Z]|/|to\s|and\s)))")
SMALL_WORDS = {"Of", "And", "The", "For", "To", "In", "On"}
# The numbers at the start of a heading, such as "14.6 / 14.9" or "20.2 to 20.6".
LEADING_REFS = re.compile(r"^(?:PC-)?(\d{1,2}\.\d{1,2}[A-Z]?(?:\s*(?:/|,|and|to)\s*\d{1,2}\.\d{1,2}[A-Z]?)*)")
REF = re.compile(r"\d{1,2}\.\d{1,2}[A-Z]?")
ROMAN = re.compile(r"\b(Ii|Iii|Iv|Vi|Vii|Viii|Ix)\b")


# For contracts laid out another way: what a part is usually called, on a line of its own, in any letter case.
LOOSE_PART = re.compile(
    r"^(?:(?:form of |contract |letter of )?(?:agreement|acceptance)|(?:the )?(?:general|particular|special|supplementary) conditions(?: of (?:the )?contract| of particular application)?|"
    r"conditions of (?:the )?contract|(?:part|section|schedule|appendix|annex|annexure|exhibit|attachment) (?:[ivx]+|[a-z]|\d{1,2})|appendix to tender|contract data)"
    r"(?:\s*[:–—-]\s*.{1,80})?$", re.I)
# "14.7 Payment", "Clause 14.7 Payment", "5. Payment", "ARTICLE 5 PAYMENT".
LOOSE_CLAUSE = re.compile(r"^(?:(?:sub-)?clause|article)?\s*(\d{1,2})((?:\.\d{1,2}){0,3})([A-Z])?[.):]?\s+(?=[A-Z\"'“‘(\[])", re.I)
NOT_A_CLAUSE = re.compile(r"^\d{1,2}\s+(?:business |working |calendar )?(?:days?|weeks?|months?|years?|january|february|march|april|may|june|july|august|september|october|november|december|no\.?|nos\.?|copies)\b", re.I)
PLACED_ENOUGH = 0.7  # Less than this in a part means the contract isn't laid out the usual way.
THIN_PAGE = 30  # Fewer letters than this on a page usually means it's a scan.
MAX_PAGES = 2000


class UnreadablePdf(Exception):
    """The file can't be read as a contract. The message says why, and what to do."""


@dataclass
class Report:
    """What was read, for a person to check before it's used."""

    pages: int = 0
    thin_pages: list[int] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    clauses: int = 0
    words: int = 0
    left_out: int = 0  # Lines before the first part, such as a cover.

    @property
    def warnings(self):
        said = []
        if self.thin_pages:
            shown = ", ".join(map(str, self.thin_pages[:10])) + (" and more" if len(self.thin_pages) > 10 else "")
            said.append(f"{'Page' if len(self.thin_pages) == 1 else 'Pages'} {shown} had almost no text, so {'it' if len(self.thin_pages) == 1 else 'they'} may be a scan or a drawing. Nothing on {'it' if len(self.thin_pages) == 1 else 'them'} was read.")
        if self.missing:
            said.append(f"These clause numbers look skipped: {', '.join(self.missing[:12])}{' and more' if len(self.missing) > 12 else ''}. Check that no pages are missing.")
        if not self.clauses:
            said.append("No numbered clauses were found, so links can only point to a section, not a clause.")
        return said


@dataclass
class ParsedChunk:
    heading: str
    text: str
    clause_refs: list[str] = field(default_factory=list)


@dataclass
class ParsedPart:
    name: str
    chunks: list[ParsedChunk] = field(default_factory=list)


def parse_contract(data):
    return read_contract(data)[0]


def read_contract(data):
    """(parts, report). The usual FIDIC layout is tried first, then a looser reading for anything else."""
    from contracts.word import NotWord, is_word, read_word

    report, tops = Report(), set()
    try:
        if data[:5] == b"%PDF-" or b"%PDF-" in data[:1024]:
            lines = _pdf_lines(data, report)
        elif is_word(data):
            lines, tops = read_word(data)
        else:
            raise UnreadablePdf("This isn't a PDF or a Word (.docx) file. Save it as one of those and try again.")
    except NotWord as error:
        raise UnreadablePdf(str(error)) from error
    if sum(map(len, lines)) < 200:
        raise UnreadablePdf("There's almost no text in this file. It may be a scan, which can't be read yet. Ask for the original PDF or Word file.")
    parts = _split_into_parts(lines)
    if _placed(parts) < PLACED_ENOUGH * sum(map(len, lines)):
        parts = _split_loosely(lines, tops)
    else:
        report.left_out = next((index for index, line in enumerate(lines) if PART_HEADING.match(line) and line.isupper()), 0)
    report.words = sum(len(chunk.text.split()) for part in parts for chunk in part.chunks)
    refs = [[ref for chunk in part.chunks for ref in chunk.clause_refs] for part in parts]
    report.clauses = sum(len(set(found)) for found in refs)
    report.missing = [f"{number} in {part.name}" for part, found in zip(parts, refs) for number in _skipped(found)]
    return parts, report


def _pdf_lines(data, report):
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise UnreadablePdf("This PDF has a password. Remove it, or ask for a copy without one.")
        if len(reader.pages) > MAX_PAGES:
            raise UnreadablePdf(f"This PDF has more than {MAX_PAGES:,} pages. Upload the conditions on their own, without the drawings.")
        pages = [page.extract_text() or "" for page in reader.pages]
    except UnreadablePdf:
        raise
    except Exception as error:
        raise UnreadablePdf("This PDF couldn't be opened. It may be damaged, so ask for another copy.") from error
    if sum(len(page.strip()) for page in pages) < 200:
        raise UnreadablePdf("This PDF has almost no readable text. It's probably scanned, which can't be read yet. Ask for the original PDF or Word file.")
    report.pages = len(pages)
    report.thin_pages = [number for number, page in enumerate(pages, start=1) if len(page.strip()) < THIN_PAGE]
    return [line for page in _without_repeated_lines(pages) if not _is_contents_page(page) for line in page]


def _placed(parts):
    return sum(len(chunk.text) for part in parts for chunk in part.chunks)


def _skipped(refs):
    """Numbers missing from a run, such as 14.3 between 14.2 and 14.4. A part that only amends some clauses isn't a run."""
    clauses, missing = {}, []
    for ref in refs:
        major, _, minor = ref.partition(".")
        if minor.isdigit():
            clauses.setdefault(int(major), set()).add(int(minor))
    for major, found in sorted(clauses.items()):
        gaps = [n for n in range(min(found), max(found)) if n not in found]
        if len(found) >= 3 and gaps and len(gaps) <= len(found) / 3:
            missing += [f"{major}.{n}" for n in gaps]
    return missing


def _loose_ref(line, last):
    """The clause number a line starts with, only when it carries on from the last one. A number mid-sentence doesn't."""
    match = LOOSE_CLAUSE.match(line)
    if not match or NOT_A_CLAUSE.match(line):
        return None
    major, rest = int(match.group(1)), [int(n) for n in match.group(2).split(".") if n]
    if not rest and (len(line) > 90 or line.rstrip().endswith((",", ";"))):
        return None  # "5 Payment" is a heading. A long line that starts with a number is a sentence.
    number = (major, *rest)
    if number <= last or major > (last[0] if last else 0) + 5:
        return None
    return number


def _split_loosely(lines, tops):
    """For a contract without the usual headings: parts by their common names, clauses by numbers that keep going up."""
    parts, part, chunk, last = [], None, None, ()
    for index, line in enumerate(lines):
        if (index in tops or LOOSE_PART.match(line)) and len(line) <= 120:
            name = _tidy(line)
            part = next((found for found in parts if found.name == name), None)
            if part is None:
                part = ParsedPart(name)
                parts.append(part)
            chunk, last = None, ()
            continue
        if part is None:
            part = ParsedPart("Contract")
            parts.append(part)
        number = _loose_ref(line, last)
        if number:
            last = number
        starts = number is not None and len(number) <= 2  # 14.7.1 stays with 14.7.
        if starts:
            ref = ".".join(map(str, number))
            chunk = ParsedChunk(heading=line.split(". ")[0][:200] if len(number) == 2 else line[:200], text=line, clause_refs=[ref])
            part.chunks.append(chunk)
        elif chunk is None or len(chunk.text) > MAX_CHUNK_CHARS:
            chunk = ParsedChunk(heading=chunk.heading if chunk else part.name, text=line, clause_refs=list(chunk.clause_refs) if chunk else [])
            part.chunks.append(chunk)
        else:
            chunk.text += "\n" + line
    return [found for found in parts if found.chunks]


def _without_repeated_lines(pages):
    """Drop page headers and footers: lines that repeat on most pages, ignoring page numbers."""
    split = [[line.strip() for line in page.splitlines() if line.strip()] for page in pages]
    normal = lambda line: re.sub(r"\d+", "#", line)  # noqa: E731
    counts = Counter(normal(line) for page in split for line in set(page))
    repeated = {line for line, count in counts.items() if len(pages) >= 3 and count >= len(pages) / 2}
    return [[line for line in page if normal(line) not in repeated] for page in split]


def _is_contents_page(lines):
    ending_in_number = sum(1 for line in lines if re.search(r"\s\d{1,3}$", line))
    return any("CONTENTS" in line for line in lines[:3]) and ending_in_number >= 5


def _tidy(name):
    words = ROMAN.sub(lambda match: match.group(0).upper(), " ".join(name.split()).title()).split(" ")
    return " ".join(word.lower() if index and word in SMALL_WORDS else word for index, word in enumerate(words))


def _clause_refs(line):
    match = LEADING_REFS.match(line)
    if not match:
        return []
    refs = REF.findall(match.group(1))
    # Expand ranges such as "20.2 to 20.6" within the same clause.
    if " to " in match.group(1) and len(refs) == 2:
        (major, low), (major_end, high) = (ref.split(".") for ref in refs)
        if major == major_end and low.isdigit() and high.isdigit():
            refs = [f"{major}.{number}" for number in range(int(low), int(high) + 1)]
    return refs


def _split_into_parts(lines):
    parts = []
    part = None
    chunk = None
    index = 0
    while index < len(lines):
        line = lines[index]
        if PART_HEADING.match(line) and line.isupper():
            name = line
            if BARE_HEADING.match(line):
                # The title can wrap, so take up to two following upper-case lines.
                title = []
                while index + 1 < len(lines) and len(title) < 2:
                    following = lines[index + 1]
                    if not following.isupper() or PART_HEADING.match(following) or CLAUSE_START.match(following):
                        break
                    title.append(following)
                    index += 1
                if title:
                    name = f"{line} — {' '.join(title)}"
            existing = next((candidate for candidate in parts if candidate.name == _tidy(name)), None)
            part = existing or ParsedPart(_tidy(name))
            if not existing:
                parts.append(part)
            chunk = None
        elif part is not None:
            if CLAUSE_START.match(line) or chunk is None or len(chunk.text) > MAX_CHUNK_CHARS:
                refs = _clause_refs(line) if CLAUSE_START.match(line) else (chunk.clause_refs if chunk else [])
                heading = line.split(". ")[0][:200] if CLAUSE_START.match(line) else (chunk.heading if chunk else part.name)
                chunk = ParsedChunk(heading=heading, text=line, clause_refs=refs)
                part.chunks.append(chunk)
            else:
                chunk.text += "\n" + line
        index += 1
    return [part for part in parts if part.chunks]
