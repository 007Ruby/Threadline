"""Read the figures out of a payment email: what was asked for, certified, deducted or paid. No AI.

It only finds amounts written in the email or its attachments, and keeps the sentence each came from, so the form a
person checks is already filled in and every figure can be traced. Anything unclear is left blank, never guessed.
"""
import re
from decimal import Decimal

from records.attachments import item_text
from tracking.models import PaymentLine

MONEY = r"(?:(?:AED|Dhs?\.?|SAR|QAR|OMR|USD|EUR|GBP)\s*)(\d[\d,]*(?:\.\d+)?)(\s*(?:million|m)\b)?"
FIGURE = r"(\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?)()"  # In a certificate's table the currency is often only in the heading.
# The number in "Interim Statement No. 7", "IPC 7" or "Payment Application 7".
NUMBER = re.compile(r"\b(?:IPC|IPA|payment certificate|statement|payment application)\s*(?:no\.?|number|#)?\s*(\d{1,3})\b", re.I)

# Where the figure a step needs is usually written, best first. The gap can't cross a sentence or another amount.
GAP = r"(?:(?!(?<!\bNo)\.\s|\d{1,3},\d{3}).){0,60}?"  # "No. 6" isn't the end of a sentence.
LOOK_FOR = {
    "ipc": [rf"certif\w*{GAP}{MONEY}", rf"{MONEY}\s+(?:is|has been|was)\s+certified", rf"(?:net\s+)?amount\s+(?:certified|due|payable){GAP}{FIGURE}"],
    "receipt": [rf"(?:paid|payment\s+of|transfer(?:red)?|remit\w*|received){GAP}{MONEY}", rf"{MONEY}\s+(?:is|has been|was)\s+(?:paid|transferred|remitted)",
                rf"amount\s+(?:paid|transferred|remitted){GAP}{FIGURE}"],
    "statement": [rf"(?:statement|application|claim(?:ed|ing)?|total){GAP}{MONEY}", rf"(?:total|amount)\s+(?:claimed|due|applied\s+for){GAP}{FIGURE}"],
}
# A sentence that lists what was left out of the certificate.
LEFT_OUT = re.compile(r"\b(?:deduct\w*|not\s+certified|disallow\w*|withh\w*|refus\w*|reject\w*|retention|recover\w*|less)\b", re.I)
KINDS = [
    (re.compile(r"\bretention\b", re.I), PaymentLine.Kind.RETENTION),
    (re.compile(r"\badvance\b", re.I), PaymentLine.Kind.ADVANCE_RECOVERY),
]


def number_in(text):
    """The statement or certificate number written in a title, such as 7, or None."""
    found = NUMBER.search(text or "")
    return int(found.group(1)) if found else None


def _decimal(figure, million):
    value = Decimal(figure.replace(",", "").rstrip("."))
    return (value * 1_000_000 if million and million.strip() else value).quantize(Decimal("0.01"))


def _sentences(text):
    """Sentences as they're written. "No. 7" and "Dhs. 5" don't end one."""
    parts = re.split(r"(?<!\bNo\.)(?<!\bDhs\.)(?<=[.!?])\s+|\n+", text)
    return [part.strip() for part in parts if part.strip()]


def _main_amount(sentences, step):
    for pattern in LOOK_FOR[step]:
        for sentence in sentences:
            found = re.search(pattern, sentence, re.I)
            if found:
                return _decimal(found.group(1), found.group(2)), sentence
    # The only amount in the whole email can't be mistaken for another.
    amounts = [(_decimal(*pair), sentence) for sentence in sentences for pair in re.findall(MONEY, sentence, re.I)]
    return amounts[0] if len({amount for amount, _ in amounts}) == 1 else (None, "")


def _left_out(sentences, certified):
    """What the certificate leaves out. Retention and advance recovery are normal; anything else starts as refused work."""
    lines = []
    for sentence in sentences:
        if not LEFT_OUT.search(sentence):
            continue
        amounts = list(re.finditer(MONEY, sentence, re.I))
        for index, found in enumerate(amounts):
            amount = _decimal(found.group(1), found.group(2))
            if amount == certified:
                continue
            until = amounts[index + 1].start() if index + 1 < len(amounts) else len(sentence)
            after = sentence[found.end():until]
            # "less retention of AED 5" says what it is before the figure; "AED 5 of retention" says it after.
            before = sentence[amounts[index - 1].end() if index else 0:found.start()]
            first, second = (before, after) if re.search(r"(?:\bof|:)\s*$", before, re.I) else (after, before)
            kind = next((kind for words in (first, second) for pattern, kind in KINDS if pattern.search(words)), PaymentLine.Kind.REFUSED)
            lines.append({"kind": kind.value, "amount": str(amount), "quote": sentence[:300]})
    return lines


def read(item, step):
    """What the email says for this step: {"amount", "quote", "lines"}. amount is None when it isn't clear."""
    sentences = _sentences(item_text(item))
    amount, quote = _main_amount(sentences, step)
    return {"amount": str(amount) if amount is not None else None, "quote": quote[:300],
            "lines": _left_out(sentences, amount) if step == "ipc" else []}
