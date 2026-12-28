"""The figures in a piece of writing, and which of them aren't in what it was written from. No AI.

Used on drafts and chat answers. Amounts, dates, numbers of days, percentages and clause numbers count. A small number
on its own, such as "2 crews", doesn't, as it's as likely to be said in words in the source.
"""
import re
from datetime import date
from decimal import Decimal

from records.quotes import NUMBERS, WORDED

MONTHS = {name: n for n, name in enumerate("january february march april may june july august september october november december".split(), start=1)}
MONTHS |= {name[:3]: n for name, n in list(MONTHS.items())} | {"sept": 9}
MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))
DATES = [
    re.compile(r"\b(?P<y>\d{4})-(?P<m>\d{2})-(?P<d>\d{2})\b"),
    re.compile(rf"\b(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?(?P<month>{MONTH})\b\.?(?:,?\s+(?P<y>\d{{4}}))?", re.I),
    re.compile(rf"\b(?P<month>{MONTH})\s+(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s+(?P<y>\d{{4}}))?", re.I),
    re.compile(r"\b(?P<d>\d{1,2})/(?P<m>\d{1,2})/(?P<y>\d{4})\b"),
]
NUMBER = re.compile(r"(?<![\w.,-])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)*)(\s*(?:million|m)\b)?", re.I)
UNIT = re.compile(r"^\s*(?:\([\w\s-]+\))?[\s-]*(?:%|per\s?cent|(?:calendar|working|business|additional|extra|more)?\s*(?:days?|weeks?|months?)\b)", re.I)
MONEY = re.compile(r"(?:AED|Dhs?\.?|SAR|QAR|OMR|USD|EUR|GBP|[$£€])\s*$", re.I)
CLAUSE = re.compile(r"\b(?:clauses?|articles?)\s*$", re.I)
AGO = re.compile(r"^\s*(?:days?|weeks?|months?)\s+(?:ago|late|overdue|left|remaining)\b", re.I)  # Counted from today, so never in a source.
WORDS = re.compile(rf"\b({WORDED})\b", re.I)


def _dates(text):
    """[(month, day, year or None, as written, start, end)], and the text with them blanked so their numbers aren't read twice."""
    found = []
    for pattern in DATES:
        for match in pattern.finditer(text):
            parts = match.groupdict()
            month = int(parts["m"]) if parts.get("m") else MONTHS[parts["month"].lower()]
            day, year = int(parts["d"]), int(parts["y"]) if parts.get("y") else None
            if 1 <= month <= 12 and 1 <= day <= 31:
                found.append((month, day, year, match.group(0)))
        text = pattern.sub(lambda m: " " * len(m.group(0)), text)
    return found, text


def _value(digits, million):
    if digits.count(".") > 1:
        return digits  # A clause such as 14.2.1.
    value = Decimal(digits.replace(",", ""))
    return str((value * 1_000_000 if million else value).normalize())


def figures(text):
    """What the text states: ("date", (month, day, year)) or ("number", value), each with how it's written."""
    dates, rest = _dates(text or "")
    found = [(("date", (month, day, year)), written) for month, day, year, written in dates]
    for match in NUMBER.finditer(rest):
        digits, million = match.groups()
        before, after = rest[:match.start()], rest[match.end():]
        if AGO.match(after):
            continue
        money, clause, unit = MONEY.search(before), CLAUSE.search(before), UNIT.match(after)
        if not (money or clause or unit or million or "," in digits or len(digits.split(".")[0]) > 2):
            continue
        written = ((money or clause).group(0) if money or clause else "") + match.group(0) + (unit.group(0) if unit else "")
        found.append((("number", _value(digits, million)), " ".join(written.split())))
    return found


def _known(text):
    dates, rest = _dates(text)
    numbers = {_value(digits, million) for digits, million in NUMBER.findall(rest)} | {str(NUMBERS[word.lower()]) for word in WORDS.findall(rest)}
    return dates, numbers


def missing(text, source, dates=()):
    """Figures the text states that the source doesn't, as written, in order and once each. dates are days known some other way."""
    known_dates, numbers = _known(source or "")
    days = {(month, day) for month, day, _, _ in known_dates} | {(d.month, d.day) for d in dates if isinstance(d, date)}
    full = {(month, day, year) for month, day, year, _ in known_dates if year} | {(d.month, d.day, d.year) for d in dates if isinstance(d, date)}
    years = {(month, day) for month, day, year, _ in known_dates if year is None}
    absent = []
    for (kind, value), written in figures(text):
        if kind == "date":
            month, day, year = value
            there = (month, day) in days if year is None else (month, day, year) in full or (month, day) in years
        else:
            there = value in numbers
        if not there and written not in absent:
            absent.append(written)
    return absent
