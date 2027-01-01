"""Build what the chatbot reads for one question. Each section has its own method, so it's easy to change one.

Every source gets a short key ([C1], [E1], [I1], [N1]) that the answer cites and the app turns into links.

A chat is private to its asker, so it may read their own private and unfiled records as well as shared ones. Each
such record is labelled PRIVATE in the prompt and marked private as a source, so the answer can flag every use.
"""
from dataclasses import dataclass, field

from django.utils import timezone

from assistant.models import Note
from contracts.search import contract_strategy, current_parts
from records.attachments import item_text
from records.held import held
from records.event_search import similar_events
from records.models import AISuggestion, Event, Item, ItemEventLink
from records.selectors import events_with_summary
from records.visibility import links_for_audience

# How a record only the asker can see is labelled in the prompt. The instructions say what to do with it.
# Shown in place of an email that seems written to the AI, until a person has looked at it.
UNREAD = "(Not read. It seems to be written to an AI, so someone has to look at it first.)"
PRIVATE_MARK = "(PRIVATE: only the person asking can see this)"

MAX_RECORD_CHARS = 1500
MAX_RECORDS_PER_EVENT = 25
MAX_EVENTS_LISTED = 60
MAX_INBOX_ITEMS = 20
MAX_INBOX_CHARS = 500


@dataclass
class Source:
    key: str
    kind: str  # clause, event, item or note
    label: str
    excerpt: str = ""
    chunk_id: str | None = None
    event_id: str | None = None
    item_id: str | None = None
    note_id: str | None = None
    private: bool = False  # Only the asker can see it.


@dataclass
class PromptContext:
    text: str
    sources: dict[str, Source] = field(default_factory=dict)
    preferences: list[str] = field(default_factory=list)


class ContextBuilder:
    def __init__(self, project, user, provider, shared_only=False):
        """shared_only builds from shared records alone, for output that may be published, such as a claim or RFI."""
        self.project, self.user, self.provider = project, user, provider
        self.audience = None if shared_only else user
        self.sources = {}
        self.counters = {}

    def build(self, question, attached_event_ids=()):
        sections = [
            self._project(),
            self._priority(),
            self._contract(question),
            self._changes(),
            self._events_overview(),
            self._payments(),
            self._event_records(question, attached_event_ids),
            self._inbox(),
            self._statements(),
        ]
        text = "<context>\n" + "\n\n".join(section for section in sections if section) + "\n</context>"
        return PromptContext(text=text, sources=self.sources, preferences=self._preferences())

    def _add(self, prefix, **fields):
        self.counters[prefix] = self.counters.get(prefix, 0) + 1
        key = f"{prefix}{self.counters[prefix]}"
        self.sources[key] = Source(key=key, **fields)
        return key

    def _project(self):
        p = self.project
        return (
            f"<project>\nName: {p.name}\nEmployer: {p.employer_name or 'not recorded'}\n"
            f"Contractor: {p.contractor_name or 'not recorded'}\nEngineer: {p.engineer_name or 'not recorded'}\n"
            f"Today's date: {timezone.localdate().isoformat()}\n</project>"
        )

    def _priority(self):
        parts = list(current_parts(self.project).order_by("precedence_rank", "position"))
        if not parts:
            return "<contract_priority>\nNo contract has been added.\n</contract_priority>"
        if any(part.precedence_rank is None for part in parts):
            lines = "\n".join(f"- {part.name}" for part in parts)
            return f"<contract_priority>\nNot confirmed by the user. Parts:\n{lines}\n</contract_priority>"
        lines = "\n".join(f"{part.precedence_rank}. {part.name}" for part in parts)
        return f"<contract_priority>\nConfirmed order, highest priority first:\n{lines}\n</contract_priority>"

    def _contract(self, question):
        passages = contract_strategy(self.provider).passages(self.project, question)
        if not passages:
            return "<contract_passages>\nNo matching contract text was found.\n</contract_passages>"
        blocks = []
        for passage in passages:
            label = f"{passage.part}, {passage.heading}" if passage.part else passage.heading
            key = self._add("C", kind="clause", label=label, excerpt=passage.text, chunk_id=passage.chunk_id)
            blocks.append(f"[{key}] {label}\n{passage.text}")
        return "<contract_passages>\n" + "\n\n".join(blocks) + "\n</contract_passages>"

    def _changes(self):
        """What has changed since the contract was signed, worked out by code."""
        from tracking import contract_changes

        said = contract_changes.words(self.project)
        return f"<contract_changes>\n{said}\n</contract_changes>" if said else ""

    def _events_overview(self):
        from tracking import disputes

        events = events_with_summary(self.project, self.user).order_by("-created_at")[:MAX_EVENTS_LISTED]
        if not events:
            return "<events>\nNo events yet.\n</events>"
        lines = []
        self.event_keys = {}
        for event in events:
            key = self._add("E", kind="event", label=event.title, event_id=str(event.pk))
            self.event_keys[event.pk] = key
            due = f", next due {event.next_due}" if event.next_due else ""
            dispute = "".join(f" {said}" for said in map(disputes.words, event.issues.filter(kind="notice", outcome="")) if said)
            kind = f"{event.type_name or event.get_type_display()}, " if event.type else ""
            lines.append(f"[{key}] {event.title} ({kind}{event.get_status_display().lower()}, {event.item_count} records{due}){dispute}{self._variation(event)}")
        return "<events>\n" + "\n".join(lines) + "\n</events>"

    def _payments(self):
        """Each payment's amounts, dates and status, worked out by code, so answers about money never guess."""
        from tracking import payments
        from tracking.models import Payment

        lines = []
        for payment in Payment.objects.filter(project=self.project).select_related("file").order_by("-month"):
            key = self._add("E", kind="event", label=payment.title, event_id=str(payment.file_id))
            self.event_keys = {**getattr(self, "event_keys", {}), payment.file_id: key}
            due = ", ".join(f"{name} due {day}" for name, day in payments.due_dates(payment).items() if day)
            lines.append(
                f"[{key}] {payment.title}: {payments.status(payment)}. Asked for {payment.asked_amount or 'not recorded'}, "
                f"certified {payment.certified_amount or 'not yet'}, {payments.invoice_words(payment)}, received {payments.received(payment)}, "
                f"refused {payments.refused_amount(payment)}. {due or 'No due dates yet'}."
            )
        return f"<payments>\nAmounts in {self.project.currency}.\n" + "\n".join(lines) + "\n</payments>" if lines else ""

    def _variation(self, event):
        """What's recorded on a change to the work and its due dates, worked out by code. Empty for any other event."""
        from tracking import variations

        variation = variations.of(event)
        if variation is None:
            return ""
        found = {name: variations.explain(variation, rule) for name, rule in (("price", "variation_price"), ("the Engineer's answer", "variation_reply"), ("notice", "notice"))}
        due = ", ".join(f"{name} due {why['due']}" for name, why in found.items() if why)
        return f" {variations.words(variation)} {due or 'No due dates yet'}."

    def _event_records(self, question, attached_event_ids):
        attached = list(Event.objects.filter(project=self.project, pk__in=list(attached_event_ids), binned_at__isnull=True))
        related = similar_events(self.project, question, self.provider) if self.provider else []
        chosen = {event.pk: event for event in attached + related}
        if not chosen:
            return ""
        blocks = [self._one_event(event) for event in chosen.values()]
        return "<records>\n" + "\n\n".join(blocks) + "\n</records>"

    def _one_event(self, event):
        key = getattr(self, "event_keys", {}).get(event.pk) or self._add("E", kind="event", label=event.title, event_id=str(event.pk))
        lines = [f"Event [{key}] {event.title}: {event.description or 'no description'}"]
        links = (
            event.item_links.filter(unlinked_at__isnull=True).filter(links_for_audience(self.audience))
            .select_related("item").order_by("item__occurred_at")
        )
        for link in links[:MAX_RECORDS_PER_EVENT]:
            item = link.item
            full = UNREAD if held(item) else item_text(item)  # The email and the text of its attachments.
            body = full[:MAX_RECORD_CHARS] + ("…" if len(full) > MAX_RECORD_CHARS else "")
            item_key = self._add(
                "I", kind="item", label=item.title, excerpt=body, item_id=str(item.pk), event_id=str(event.pk), private=item.private,
            )
            mark = f" {PRIVATE_MARK}" if item.private else ""
            lines.append(f"[{item_key}]{mark} {item.day} {item.get_type_display()}: {item.title}\n{body}")
        for deadline in event.deadlines.order_by("due_date"):
            lines.append(f"Due date: {deadline.action}, {deadline.due_date or 'no fixed date'} ({deadline.get_status_display().lower()})")
        return "\n".join(lines)

    def _inbox(self):
        """Items waiting in Action required, so the chatbot can answer about what's still undecided."""
        if self.audience is None:
            return ""  # Unfiled items are private, so they never feed output meant for sharing.
        waiting = (
            # The asker's own unfiled items only. Nobody else can see them, so each is private.
            Item.objects.filter(
                project=self.project, owner=self.user, type__in=[Item.Type.EMAIL, Item.Type.MANUAL], not_relevant=False,
                binned_at__isnull=True,
            )
            # A subquery, because excluding on the link table directly also drops items that were never linked.
            .exclude(pk__in=ItemEventLink.objects.filter(unlinked_at__isnull=True).values("item_id"))
            .select_related("email").order_by("-occurred_at")[:MAX_INBOX_ITEMS]
        )
        lines = []
        for item in waiting:
            body = UNREAD if held(item) else item.body[:MAX_INBOX_CHARS] + ("…" if len(item.body) > MAX_INBOX_CHARS else "")
            key = self._add("I", kind="item", label=item.title, excerpt=body, item_id=str(item.pk), private=True)
            sender = getattr(item, "email", None)
            if sender is None:
                source = "manual record"
            elif sender.direction == "sent":
                source = f"email you sent to {', '.join(sender.from_to_cc.get('to', []))}"
            else:
                source = f"email from {sender.from_to_cc.get('from', '')}"
            warning = f" (flagged as possible phishing: {item.suspicious_reason})" if item.suspicious_reason else ""
            lines.append(f"[{key}] {PRIVATE_MARK} {item.day} {source}: {item.title}{warning}{self._suggested(item)}\n{body}")
        if not lines:
            return ""
        return "<inbox>\nItems in Action required, waiting for an event decision:\n" + "\n\n".join(lines) + "\n</inbox>"

    def _suggested(self, item):
        suggestion = item.suggestions.filter(status=AISuggestion.Status.PENDING).select_related("event").first()
        if suggestion is None:
            return ""
        if suggestion.event:
            return f" (suggested event: {suggestion.event.title})"
        return f" (suggested new event: {suggestion.payload.get('title', '')})"

    def _statements(self):
        notes = Note.objects.filter(project=self.project, note_type=Note.NoteType.CONTRACT_STATEMENT)
        if not notes:
            return ""
        lines = []
        for note in notes:
            key = self._add("N", kind="note", label="Contract statement", excerpt=note.text, note_id=str(note.pk))
            lines.append(f"[{key}] {note.text}")
        return "<contract_statements>\n" + "\n".join(lines) + "\n</contract_statements>"

    def _preferences(self):
        # Theirs in every project, whichever one they were added from.
        notes = Note.objects.filter(note_type=Note.NoteType.PREFERENCE, user=self.user).order_by("created_at")
        return [note.text for note in notes]
