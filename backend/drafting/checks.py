"""What a person should look at in a draft before it's published. Nothing here blocks: they can publish anyway.

- Figures: an amount, date, number of days or clause number the draft states that isn't in any record, clause or comment
  behind it, or in what Threadline holds about the event.
- Wording that could cost you: taking the blame, giving up a right, or "full and final".
- A notice that doesn't name the clause it's given under.
"""
import re

from django.utils import timezone

from core.figures import missing
from drafting.models import Draft, DraftFact
from records.attachments import item_text
from records.models import ItemEventLink
from records.visibility import link_shared

RISKY = [
    ("It may take the blame", re.compile(r"\b(?:our (?:own )?(?:fault|mistake|error|negligence|failure)|we (?:accept|admit|acknowledge) (?:full |our |the |any )?(?:fault|blame|liability|responsibility)|"
                                         r"we (?:caused|are (?:to blame|responsible|liable)|failed to)|due to our (?:delay|error|failure|mistake))\b", re.I)),
    ("It may give up a right", re.compile(r"\b(?:we (?:hereby )?(?:waive|give up|forgo|relinquish|withdraw|release)|we (?:will|shall|do) not (?:claim|pursue|seek)|no further claims?|"
                                          r"without (?:any )?(?:claim|entitlement)|at no (?:extra |additional )?cost to the (?:employer|client))\b", re.I)),
    ("It may close the matter for good", re.compile(r"\b(?:full and final|final settlement|in full settlement|fully settled|final and binding)\b", re.I)),
]
NOTICES = (Draft.Kind.NOTICE, Draft.Kind.SUSPENSION, Draft.Kind.TERMINATION)
CLAUSE = re.compile(r"\b(?:sub-?)?clause\s+\d", re.I)


def _event(draft):
    if draft.event_id:
        return draft.event
    link = draft.item.event_links.filter(unlinked_at__isnull=True).select_related("event").first() if draft.item_id else None
    return link.event if link else None


def _known(draft):
    """(everything the draft could rightly quote, days Threadline holds)."""
    from drafting.sources import _recorded

    facts = list(draft.facts.select_related("item", "chunk", "comment"))
    texts = [f"{fact.chunk.heading} {fact.chunk.text}" for fact in facts if fact.chunk_id] + [fact.quote for fact in facts] + [comment.text for comment in draft.comments.all()]
    items = {fact.item for fact in facts if fact.item_id} | ({draft.item} if draft.item_id else set())
    days, event = [timezone.localdate()], _event(draft)
    if event is not None:
        texts.append(_recorded(event))
        days += [event.aware_on, event.occurred_on, *event.milestones.values_list("on_date", flat=True), *event.deadlines.values_list("due_date", flat=True)]
        for sent in event.sent_records.all():
            texts.append(sent.title)
            days += [sent.sent_on, sent.received_on]
        items |= {link.item for link in ItemEventLink.objects.filter(event=event, unlinked_at__isnull=True).filter(link_shared()).select_related("item")}
    for item in items:
        texts.append(f"{item.title}\n{item_text(item)}")
        days.append(item.day)
    return "\n".join(texts), days


def _sentences(draft):
    return [sentence for section in draft.current().content.get("sections", []) for sentence in section["sentences"]]


def figures(draft):
    """Each figure with no source, and the sentence it's in."""
    source, days = _known(draft)
    return [{"figure": figure, "sentence": sentence["text"]} for sentence in _sentences(draft) for figure in missing(sentence["text"], source, days)]


def wording(draft):
    """Each risky phrase, why it's risky and its sentence."""
    found = [{"why": why, "words": match.group(0), "sentence": sentence["text"]} for sentence in _sentences(draft) for why, pattern in RISKY if (match := pattern.search(sentence["text"]))]
    if draft.kind in NOTICES and not any(CLAUSE.search(sentence["text"]) for sentence in _sentences(draft)) and not draft.facts.filter(source=DraftFact.Source.CLAUSE, rejected=False).exists():
        found.append({"why": "It doesn't name a clause", "words": "", "sentence": "A notice usually says which clause of the contract it's given under."})
    return found
