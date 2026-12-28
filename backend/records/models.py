import uuid

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import Q
from django.utils import timezone

from pgvector.django import VectorField

from core.ai import EMBEDDING_DIMENSIONS
from core.models import CompanyOwnedModel, CompanyQuerySet, ProjectOwnedModel


class EventManager(models.Manager.from_queryset(CompanyQuerySet)):
    """Events people see and manage. A payment's file is left out, so it never turns up in a list of events."""

    def get_queryset(self):
        return super().get_queryset().filter(is_payment=False)


class Event(ProjectOwnedModel):
    """Something that happened on the project with its records, or a file: the place a payment keeps its emails.

    A variation is an event too. What was asked for and agreed is beside it, in tracking.models.Variation. A file uses the same links, privacy, drafting and trail as an event, but it isn't one: "objects" leaves it out.
    "files" has them all, for the few places that work with any of them, such as filing an email.
    """

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        CLOSED = "closed", "Closed"

    class Type(models.TextChoices):
        """What caused it, not what it led to. A find on site that closes an area is still Site conditions."""

        VARIATION = "variation", "Variation"
        ACCESS_DELAY = "access_delay", "Access delay"
        INFORMATION_DELAY = "information_delay", "Information delay"
        SITE_CONDITIONS = "site_conditions", "Site conditions"
        OTHER = "other", "Other"

    title = models.CharField(max_length=300)
    description = models.TextField(blank=True)
    # Empty on a payment's file. An event has one type, which can be changed without touching its records.
    type = models.CharField(max_length=20, choices=Type.choices, blank=True)
    type_name = models.CharField(max_length=60, blank=True)  # What the person calls it, when it's Other.
    occurred_on = models.DateField(null=True, blank=True)
    aware_on = models.DateField(null=True, blank=True)  # When you became aware of it. A notice counts from this day.
    notice_not_needed = models.BooleanField(default=False)  # Someone turned the notice down. It can be asked again.
    first_step_not_needed = models.BooleanField(default=False)  # The same, for telling the Engineer or asking them.
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    # True for a payment's file. Its payment is event.payment (see tracking.models.Payment.file).
    is_payment = models.BooleanField(default=False)
    # Set when a person says an event that reads like a payment or a variation really is an event. See tracking/moving.py.
    stays_event = models.BooleanField(default=False)
    # Meaning-search vector of the title, description and item titles. See records/event_search.py.
    embedding = VectorField(dimensions=EMBEDDING_DIMENSIONS, null=True, blank=True)
    # Hash of the text last embedded, so the vector is only rebuilt when that text changes.
    embedding_source_hash = models.CharField(max_length=64, blank=True)
    # Set when the event is moved to the Bin: hidden everywhere, but kept with its records until restored.
    binned_at = models.DateTimeField(null=True, blank=True)
    binned_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    objects = EventManager()
    files = CompanyQuerySet.as_manager()

    def __str__(self):
        return self.title


class Item(ProjectOwnedModel):
    """One independent record: an email, manual record, real-world action or document."""

    class Type(models.TextChoices):
        EMAIL = "email", "Email"
        MANUAL = "manual", "Manual record"
        ACTION = "action", "Action"

    type = models.CharField(max_length=10, choices=Type.choices)
    title = models.CharField(max_length=500)
    occurred_at = models.DateTimeField()  # When it happened, which orders the timeline.
    added_at = models.DateTimeField(default=timezone.now)  # When Threadline recorded it.
    responds_to = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="responses")
    body = models.TextField(blank=True)
    not_relevant = models.BooleanField(default=False)
    # Document references found in the record, such as "EI-047" or "IPC 7". See records/references.py.
    references = ArrayField(models.CharField(max_length=100), default=list, blank=True)
    # Why the email looks like phishing, when it does. Shown as a warning wherever the email appears.
    suspicious_reason = models.TextField(blank=True)
    # Words that seem written to the AI. It waits until a person has looked (records/held.py).
    held_for = models.CharField(max_length=200, blank=True)
    looked_at = models.DateTimeField(null=True, blank=True)
    # Set when an unfiled item is moved to the Bin. Kept, so a synced email isn't imported again.
    binned_at = models.DateTimeField(null=True, blank=True)
    binned_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    # Whose item it is: the person whose mailbox an email arrived in, or who recorded it.
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="owned_items")
    # "Keep private": once filed, only the owner sees it. Unfiled items are private anyway. See records/visibility.py.
    private = models.BooleanField(default=False)
    # Set when the owner marks their copy "not needed" because it duplicates this item. See records/duplicates.py.
    duplicate_of = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # True while Threadline can't tell which of the owner's projects an email belongs to. It waits in "Choose a
    # project", seen only by its owner, and is kept in their first mailbox's project until they choose.
    project_unsure = models.BooleanField(default=False)

    @property
    def day(self):
        """The day it happened, where the project is. Midnight in Dubai is still the day before in UTC."""
        return timezone.localtime(self.occurred_at).date()

    class Meta:
        indexes = [models.Index(fields=["project", "occurred_at"])]


class EmailDetail(CompanyOwnedModel):
    company_parent = "item"

    class Direction(models.TextChoices):
        RECEIVED = "received", "Received"
        SENT = "sent", "Sent"

    class ReplyState(models.TextChoices):
        NOT_NEEDED = "not_needed", "No reply needed"
        NEEDED = "needed", "Reply needed"
        REPLIED = "replied", "Replied"
        DONE = "done", "Marked done"

    class LinkState(models.TextChoices):
        UNDECIDED = "undecided", "No decision"
        LINKED = "linked", "Linked to an event"
        NOT_RELEVANT = "not_relevant", "Not relevant"

    item = models.OneToOneField(Item, on_delete=models.CASCADE, related_name="email")
    mailbox = models.ForeignKey("projects.MailboxConnection", on_delete=models.PROTECT, related_name="emails")
    # Outlook's own id for the message once Outlook is connected; otherwise the Message-ID header, or a seed's key.
    graph_message_id = models.CharField(max_length=500)
    internet_message_id = models.CharField(max_length=500, blank=True)
    conversation_id = models.CharField(max_length=500, blank=True)
    direction = models.CharField(max_length=10, choices=Direction.choices)
    from_to_cc = models.JSONField(default=dict)
    summary = models.TextField(blank=True)
    reply_state = models.CharField(max_length=12, choices=ReplyState.choices, default=ReplyState.NOT_NEEDED)
    link_state = models.CharField(max_length=14, choices=LinkState.choices, default=LinkState.UNDECIDED)
    body_path = models.CharField(max_length=500, blank=True, help_text="Empty for Not relevant emails.")

    class Meta:
        constraints = [
            # A repeated notification or job can never create a second copy.
            models.UniqueConstraint(fields=["mailbox", "graph_message_id"], name="unique_email_per_mailbox")
        ]
        # Finds the same email arriving by a second route (forwarding and Outlook, say) by its Message-ID header.
        indexes = [models.Index(fields=["mailbox", "internet_message_id"], name="email_message_id_lookup")]


def attachment_path(attachment, filename):
    # A random folder per file, so names can't collide or be guessed. Files are never served directly.
    return f"attachments/{attachment.item.project_id}/{uuid.uuid4().hex}/{filename[-150:]}"


class Attachment(CompanyOwnedModel):
    """A file that came with an email, kept as it arrived, with the text read from it."""

    company_parent = "item"

    class TextSource(models.TextChoices):
        TEXT = "text", "Text layer"
        OCR = "ocr", "Read from a scan"
        MIXED = "mixed", "Text layer and scan"
        NONE = "none", "No text found"
        UNSUPPORTED = "unsupported", "File type not read"
        TOO_LARGE = "too_large", "Too large to read"

    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="attachments")
    filename = models.CharField(max_length=500)
    # A fingerprint of the file, so anyone can check it's unchanged since it arrived.
    sha256 = models.CharField(max_length=64)
    content_type = models.CharField(max_length=100, blank=True)
    size = models.PositiveIntegerField(default=0)
    file = models.FileField(upload_to=attachment_path, max_length=300, default="")
    text = models.TextField(blank=True)
    text_source = models.CharField(max_length=20, choices=TextSource.choices, default=TextSource.NONE)
    pages = models.PositiveIntegerField(default=0)

    def __str__(self):
        return self.filename


class ItemEventLink(CompanyOwnedModel):
    """Link history. An unlinked row is kept, showing where an item used to be."""

    company_parent = "item"

    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="event_links")
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="item_links")
    linked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    linked_at = models.DateTimeField(default=timezone.now)
    unlinked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            # An item can be filed under several events (meeting minutes, for example), but only once under each.
            models.UniqueConstraint(
                fields=["item", "event"], condition=Q(unlinked_at__isnull=True), name="one_active_link_per_item_event"
            )
        ]

    def save(self, *args, **kwargs):
        if self.item.project_id != self.event.project_id:
            raise ValueError("An item can only link to an event in the same project.")
        super().save(*args, **kwargs)


from records.dates import calculate_due_date  # noqa: E402


class Deadline(CompanyOwnedModel):
    """A date confirmed by a user. The AI can only propose one through AISuggestion."""

    company_parent = "event"

    class DayBasis(models.TextChoices):
        CALENDAR = "calendar", "Calendar days"
        WORKING = "working", "Working days"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        DONE = "done", "Done"
        NOT_APPLICABLE = "not_applicable", "Not applicable"

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="deadlines")
    source_item = models.ForeignKey(Item, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    action = models.CharField(max_length=300)
    start_date = models.DateField()
    period_days = models.PositiveIntegerField(null=True, blank=True, help_text="Empty means no fixed period.")
    day_basis = models.CharField(max_length=10, choices=DayBasis.choices, default=DayBasis.CALENDAR)
    due_date = models.DateField(null=True, editable=False)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.OPEN)
    status_reason = models.TextField(blank=True)
    confirmed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    # Where the period comes from. The label and quote are copies, so they survive a new contract version.
    source_chunk = models.ForeignKey("contracts.ContractChunk", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    source_label = models.CharField(max_length=300, blank=True)
    source_quote = models.TextField(blank=True)
    # Set when the date came from an AI suggestion that a person confirmed.
    suggestion = models.ForeignKey("AISuggestion", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # The date worked out from the start date and period. Kept even when a person sets the date by hand,
    # so it can be shown beside theirs and restored.
    calculated_due_date = models.DateField(null=True, blank=True)
    due_date_override = models.DateField(null=True, blank=True)
    override_reason = models.TextField(blank=True)
    # The contract date rule the period follows, such as "notice". A confirmed change to that rule moves this date,
    # unless it's done or someone changed its period or date by hand. Empty when the period was entered for this date.
    contract_rule = models.CharField(max_length=30, blank=True)
    # What the period counts from, such as "aware" or "effects_ended". A milestone of that kind on the event sets the
    # start date, so correcting the milestone moves this date with no AI involved.
    starts_from = models.CharField(max_length=20, blank=True)
    # The issue this date belongs to, such as a notice issue's "Give notice". Empty for dates added on their own.
    issue = models.ForeignKey("tracking.Issue", null=True, blank=True, on_delete=models.SET_NULL, related_name="deadlines")

    def save(self, *args, **kwargs):
        self.calculated_due_date = calculate_due_date(self.start_date, self.period_days, self.day_basis)
        # due_date is what everything else reads, so it always holds the date in force.
        self.due_date = self.due_date_override or self.calculated_due_date
        super().save(*args, **kwargs)


class AISuggestion(ProjectOwnedModel):
    class Type(models.TextChoices):
        EXISTING_EVENT = "existing_event", "Existing event"
        NEW_EVENT = "new_event", "New event"
        NOT_RELEVANT = "not_relevant", "Not relevant"
        TIME_BAR = "time_bar", "Possible time bar"
        NEXT_STEP = "next_step", "Next step"
        EVIDENCE_GAP = "evidence_gap", "Evidence gap"
        DUE_DATE = "due_date", "Due date"
        # Suggestion cards on events. The AI may only pick one of these and write its one-sentence reason.
        NOTICE_NEEDED = "notice_needed", "Notice needed"
        RFI_NEEDED = "rfi_needed", "RFI needed"
        LATE_ANSWER_NOTICE = "late_answer_notice", "Late answer needs notice"
        RFI_ANSWERED = "rfi_answered", "RFI answered"
        MARK_SENT = "mark_sent", "Mark as sent"
        OUT_OF_DATE = "out_of_date", "Out of date"
        SETTLED_CHECK = "settled_check", "Is this settled?"
        REOPEN_EVENT = "reopen_event", "Reopen the event"
        EFFECTS_ENDED = "effects_ended", "Have the effects ended?"
        # Worked out by code, never by the AI.
        WANT_CLAIM = "want_claim", "Do you want to claim?"
        DETAILED_CLAIM_DUE = "detailed_claim_due", "Detailed claim due"
        LATE_REPLY = "late_reply_follow_up", "Follow up a late reply"
        INTERIM_CLAIM_DUE = "interim_claim_due", "Interim claim due"
        FINAL_CLAIM_DUE = "final_claim_due", "Final claim due"
        # Payment cards, all worked out by code.
        STATEMENT_DUE = "statement_due", "IPA due"
        STATEMENT_SENT = "statement_sent", "IPA sent"
        IPC_RECEIVED = "ipc_received", "IPC received"
        IPC_LATE = "ipc_late", "IPC late"
        INVOICE_NEEDED = "invoice_needed", "Tax invoice not sent"
        PAYMENT_RECEIVED = "payment_received", "Payment received"
        PAYMENT_LATE = "payment_late", "Payment late"
        REFUSED_WORK = "refused_work", "Refused work to decide"
        # Variation cards, worked out by code.
        VARIATION_PRICED = "variation_priced", "Price for a variation sent"
        VARIATION_ANSWERED = "variation_answered", "Variation answered"
        IN_WRITING = "in_writing", "Instruction now in writing"
        DETAILS_ASKED = "details_asked", "More asked for on a claim"
        IN_DISPUTE = "in_dispute", "A claim is in dispute"
        AMENDMENT = "amendment", "Contract amendment received"
        CLAIM_REJECTED = "claim_rejected", "Claim rejected"
        # What caused the event turned out to be something else.
        TYPE_CHANGE = "type_change", "Change the event's type"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Rejected"

    item = models.ForeignKey(Item, null=True, blank=True, on_delete=models.CASCADE, related_name="suggestions")
    event = models.ForeignKey(Event, null=True, blank=True, on_delete=models.CASCADE, related_name="suggestions")
    type = models.CharField(max_length=30, choices=Type.choices)
    payload = models.JSONField(default=dict, blank=True)
    reason = models.TextField(blank=True)
    confidence = models.FloatField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)
    # Suggestion cards (see tracking/suggestions.py). Every one has at least one source: [{"item_id", "quote"}].
    issue = models.ForeignKey("tracking.Issue", null=True, blank=True, on_delete=models.CASCADE, related_name="suggestions")
    payment = models.ForeignKey("tracking.Payment", null=True, blank=True, on_delete=models.CASCADE, related_name="suggestions")
    sources = models.JSONField(default=list, blank=True)
    clause = models.JSONField(default=dict, blank=True)  # {"chunk_id", "label", "quote"} when a contract rule applies.
    # "Threadline says … → Email says …": [{"field", "label", "current", "proposed"}], each one ticked to apply.
    changes = models.JSONField(default=list, blank=True)
    ai_values = models.JSONField(default=dict, blank=True)  # What the AI or code proposed.
    chosen_values = models.JSONField(default=dict, blank=True)  # What the person chose instead, kept beside it.
    # Records already weighed. A dismissed suggestion only comes back for a record not in this list.
    evidence_ids = ArrayField(models.UUIDField(), default=list, blank=True)
    new_evidence = models.CharField(max_length=300, blank=True)
    dismiss_reason = models.CharField(max_length=30, blank=True)
    done_on = models.DateField(null=True, blank=True)  # "Already done", and when.
    remind_at = models.DateField(null=True, blank=True)


def inbox_tab(email):
    """Calculate which Inbox tab an email belongs to. Every email lands in exactly one."""
    has_open_time_bar = email.item.suggestions.filter(
        type=AISuggestion.Type.TIME_BAR, status=AISuggestion.Status.PENDING
    ).exists()
    if (
        email.reply_state == EmailDetail.ReplyState.NEEDED
        or email.link_state == EmailDetail.LinkState.UNDECIDED
        or has_open_time_bar
    ):
        return "action_required"
    return "filed" if email.link_state == EmailDetail.LinkState.LINKED else "not_relevant"












class DuplicateCheck(ProjectOwnedModel):
    """The AI's answer to "is this forward a copy of that email?", so it's asked once per pair."""

    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="+")
    candidate = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="+")
    is_copy = models.BooleanField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["item", "candidate"], name="one_duplicate_check_per_pair")]
