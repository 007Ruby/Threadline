"""Find document references in a record, such as EI-047, RFI-112, IPC 7 or a letter number.

Exact patterns, no AI: the same reference written two ways ("EI 47", "EI-047") becomes one key, so records about the
same instruction, certificate or letter can be linked with certainty.
"""
import re

# Instruction and query numbers: Engineer's/Site Instructions, Variation Orders, RFIs, NCRs and Technical Queries.
NUMBERED = re.compile(r"\b(EI|SI|VO|VOR|RFI|NCR|TQ)\s*[-–]?\s*(?:No\.?\s*)?(\d{1,5})\b", re.I)
CERTIFICATE = re.compile(r"\b(?:IPC|Interim Payment Certificate)\s*(?:No\.?\s*)?(\d{1,3})\b", re.I)
STATEMENT = re.compile(r"\b(?:Interim\s+)?Statement\s+No\.?\s*(\d{1,3})\b", re.I)
INVOICE = re.compile(r"\bINV\s*[-–]?\s*(\d{3,8})\b", re.I)
DRAWING = re.compile(r"\b(?:drawing|dwg)\.?\s+(?:No\.?\s*)?([A-Z]{1,4}-\d{2,5})\b", re.I)
# Letter references such as AECOM/BC/L/0412: capitals, then at least two more parts joined by slashes.
LETTER = re.compile(r"\b[A-Z]{2,}(?:/[A-Z0-9-]{1,12}){2,}\b")


def find_references(text):
    """Every reference in the text, as canonical keys, in order of first mention."""
    found = []
    for prefix, number in NUMBERED.findall(text):
        found.append(f"{prefix.upper()}-{int(number):03d}")
    found += [f"IPC {int(n)}" for n in CERTIFICATE.findall(text)]
    found += [f"Statement {int(n)}" for n in STATEMENT.findall(text)]
    found += [f"INV-{n}" for n in INVOICE.findall(text)]
    found += [f"Drawing {d.upper()}" for d in DRAWING.findall(text)]
    found += LETTER.findall(text)
    return list(dict.fromkeys(found))


def refresh_references(item):
    """Store the references in an item's title, text and attachments."""
    from records.attachments import item_text

    item.references = find_references(f"{item.title}\n{item_text(item)}")
    item.save(update_fields=["references"])
    return item.references
