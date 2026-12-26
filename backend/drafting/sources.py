"""What the AI may read for a draft, keyed so its answer can cite each source: [R1] records, [C1] contract clauses,
[U1] the author's comments.

The visibility rule decides the records: a claim or RFI can be published to the whole project, so it reads shared
records only, even while it's private to its author. Responses choose their own records; see responses.py.
"""
from dataclasses import dataclass, field

from accounts.domains import company_addresses, company_domains, is_internal
from contracts.search import contract_strategy
from records.attachments import item_text
from records.selectors import visible_links
from records.visibility import links_for_audience

MAX_RECORDS = 40
MAX_RECORD_CHARS = 1500
MAX_CLAUSE_CHARS = 1500


@dataclass
class Sources:
    records: dict = field(default_factory=dict)  # "R1" -> Item
    clauses: dict = field(default_factory=dict)  # "C1" -> Passage
    comments: dict = field(default_factory=dict)  # "U1" -> DraftComment
    internal: set = field(default_factory=set)  # Keys of records only the company's own team has seen.
    note: str = ""  # Shown to the author after the draft, such as what a response couldn't use.
    preface: str = ""  # Extra context for the AI, such as the email being answered.

    def text_of(self, key):
        if key in self.records:
            return item_text(self.records[key])
        if key in self.clauses:
            return self.clauses[key].text
        if key in self.comments:
            return self.comments[key].text
        return ""

    def prompt(self, mark_internal=False):
        """The sources as the AI reads them. mark_internal flags records only the company's own team has seen."""
        records = "\n\n".join(
            f"[{key}] {item.occurred_at.date()} {item.get_type_display()}"
            + (" (internal)" if mark_internal and key in self.internal else "")
            + f": {item.title}\n{item_text(item, MAX_RECORD_CHARS)}"
            for key, item in self.records.items()
        )
        clauses = "\n\n".join(f"[{key}] {p.part}, {p.heading}\n{p.text[:MAX_CLAUSE_CHARS]}" for key, p in self.clauses.items())
        comments = "\n\n".join(f"[{key}] {c.text}" for key, c in self.comments.items() if c.text)
        return (
            (self.preface + "\n\n" if self.preface else "")
            + f"<records>\n{records or 'None.'}\n</records>\n\n<contract_passages>\n{clauses or 'None found.'}\n</contract_passages>\n\n"
            + f"<author_comments>\n{comments or 'None.'}\n</author_comments>"
        )


def clause_label(part, heading):
    """"General Conditions, 20.1 Claims", or just the part when the heading only repeats it."""
    part, heading = (part or "").strip(), (heading or "").strip()
    return part if not heading or heading == part else f"{part}, {heading}" if part else heading


def add_records(sources, items, project):
    domains, addresses = company_domains(project.company), company_addresses(project.company)
    for item in items:
        if len(sources.records) >= MAX_RECORDS or item in sources.records.values():
            continue
        key = f"R{len(sources.records) + 1}"
        sources.records[key] = item
        if is_internal(item, domains, addresses):
            sources.internal.add(key)


def add_clauses(sources, project, provider, question):
    for passage in contract_strategy(provider).passages(project, question):
        sources.clauses[f"C{len(sources.clauses) + 1}"] = passage


def add_comments(sources, draft):
    for comment in draft.comments.exclude(text="").order_by("created_at"):
        sources.comments[f"U{len(sources.comments) + 1}"] = comment


# What to look for in the contract, where the document's own name wouldn't find it.
SEARCH_WORDS = {"price": "Variation procedure proposal evaluation rates programme", "confirmation": "Instructions of the Engineer oral instructions confirmed in writing Variation"}


def _recorded(event):
    """What code knows about where the draft belongs. The draft still cites the records themselves."""
    if event.is_payment:
        return _payment(event)
    if event.is_variation:
        from tracking import variations

        return f"<variation>\n{variations.words(event.variation)}\n{event.variation.description}\n</variation>"
    return f"<event>\n{event.title}: {event.description or 'no description'}\n</event>"


def _payment(file):
    """What's recorded on the payment, worked out by code. The draft still cites the emails themselves."""
    from tracking import payments

    payment = file.payment
    due = payments.due_dates(payment)["payment"]
    return (
        f"<payment>\n{payment.title}: {payments.status(payment)}. Currency {payment.project.currency}. "
        f"Asked for {payment.asked_amount or 'not recorded'}, certified {payment.certified_amount or 'not yet'} on "
        f"{payment.certified_on or 'no date'}, {payments.invoice_words(payment)}, received {payments.received(payment)}, due {due or 'not known'}.\n</payment>"
    )


def event_sources(draft, provider):
    """A claim or RFI: the event's shared records, the relevant contract passages and the author's comments."""
    event = draft.event
    sources = Sources()
    links = (
        visible_links().filter(event=event).filter(links_for_audience())
        .select_related("item", "item__email").order_by("item__occurred_at")
    )
    items = [link.item for link in links]
    # Records the author chose come first, so the record limit never drops one.
    required = {str(pk) for pk in draft.required_items}
    add_records(sources, sorted(items, key=lambda item: str(item.pk) not in required), draft.project)
    add_clauses(sources, draft.project, provider, f"{SEARCH_WORDS.get(draft.kind, draft.get_kind_display())} {event.title} {event.description}")
    add_comments(sources, draft)
    sources.preface = _recorded(event)
    from tracking.linked_claims import source_of  # Imported here: tracking builds on records.

    source = None if event.is_payment or event.is_variation else source_of(event)
    if source is not None:
        sources.preface += f"\n\nThis event was opened from:\n{_recorded(source.file)}"
    chosen = [key for key, item in sources.records.items() if str(item.pk) in required]
    if chosen:
        sources.preface += f"\n\n<must_include>\n{', '.join(chosen)}\n</must_include>"
    return sources


def gather(draft, provider):
    if draft.kind == draft.Kind.RESPONSE:
        from drafting.responses import response_sources  # Imported here: responses builds on this module.

        return response_sources(draft, provider)
    return event_sources(draft, provider)
