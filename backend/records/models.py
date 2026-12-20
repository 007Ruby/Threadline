import uuid

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import Q
from django.utils import timezone

from pgvector.django import VectorField

from core.ai import EMBEDDING_DIMENSIONS
from core.models import CompanyOwnedModel, ProjectOwnedModel


class Event(ProjectOwnedModel):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        CLOSED = "closed", "Closed"

    title = models.CharField(max_length=300)
    description = models.TextField(blank=True)
    occurred_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    # Meaning-search vector of the title, description and item titles. See records/event_search.py.
    embedding = VectorField(dimensions=EMBEDDING_DIMENSIONS, null=True, blank=True)
    # Hash of the text last embedded, so the vector is only rebuilt when that text changes.
    embedding_source_hash = models.CharField(max_length=64, blank=True)
    # Set when the event is moved to the Bin: hidden everywhere, but kept with its records until restored.
    binned_at = models.DateTimeField(null=True, blank=True)
    binned_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    def __str__(self):
        return self.title


class Item(ProjectOwnedModel):
    """One independent record: an email, manual record, real-world action or document."""

    class Type(models.TextChoices):
        EMAIL = "email", "Email"
        MANUAL = "manual", "Manual record"
        ACTION = "action", "Action"
        DOCUMENT = "document", "Document"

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
    # A fingerprint of the file, so the claim pack can show it's unchanged since it arrived.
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

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Rejected"

    item = models.ForeignKey(Item, null=True, blank=True, on_delete=models.CASCADE, related_name="suggestions")
    event = models.ForeignKey(Event, null=True, blank=True, on_delete=models.CASCADE, related_name="suggestions")
    type = models.CharField(max_length=20, choices=Type.choices)
    payload = models.JSONField(default=dict, blank=True)
    reason = models.TextField(blank=True)
    confidence = models.FloatField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)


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


class DocumentVersion(CompanyOwnedModel):
    """A draft or issued claim, RFI, follow-up or reply. Issued versions never change."""

    company_parent = "item"

    class Kind(models.TextChoices):
        REPLY = "reply", "Reply"
        CLAIM = "claim", "Claim"
        RFI = "rfi", "RFI"
        FOLLOW_UP = "follow_up", "Follow-up"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        ISSUED = "issued", "Issued"

    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="versions")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    version = models.PositiveIntegerField(default=1)
    body = models.TextField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    issued_at = models.DateTimeField(null=True, blank=True)
    sent_email_item = models.ForeignKey(Item, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # The records an issued version cites. While any issued version cites a record, it can't be hidden or unfiled.
    sources = models.ManyToManyField(Item, blank=True, related_name="cited_by_versions")
    source_keys = models.JSONField(default=dict, blank=True)  # {"S1": "<item id>"}, as cited in the body.
    published_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["item", "version"], name="unique_version_per_item")]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            stored = DocumentVersion.objects.get(pk=self.pk)
            if stored.status == self.Status.ISSUED:
                raise ValueError("Issued versions cannot change. Create a new version instead.")
        super().save(*args, **kwargs)


class Fact(ProjectOwnedModel):
    """A date, cost, amount or duration the AI found in a record, with its exact quote. Used once a person confirms it."""

    class Kind(models.TextChoices):
        DATE = "date", "Date"
        COST = "cost", "Cost"
        AMOUNT = "amount", "Amount"
        DURATION = "duration", "Duration"

    class Status(models.TextChoices):
        SUGGESTED = "suggested", "Suggested"
        CONFIRMED = "confirmed", "Confirmed"
        DISMISSED = "dismissed", "Dismissed"

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="facts")
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="facts")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    label = models.CharField(max_length=150)
    value = models.CharField(max_length=150)
    quote = models.TextField()
    # The value in a form that can be sorted and added up: a date, or a number with its currency (or days).
    value_date = models.DateField(null=True, blank=True)
    value_number = models.DecimalField(max_digits=16, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SUGGESTED)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)


class FactScan(ProjectOwnedModel):
    """A record already read for facts about an event, so it isn't read again even if it held none."""

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="+")
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="+")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["event", "item"], name="one_fact_scan_per_record_event")]


class EvidenceCheck(ProjectOwnedModel):
    """The AI's latest review of what a claim on this event would need, and what's already on file."""

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="evidence_checks")
    # [{"need", "status": "on_file" | "partial" | "missing", "why", "record_ids": [...], "clause"}]
    needs = models.JSONField(default=list)
    summary = models.TextField(blank=True)
    checked_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")


class EvidenceNudge(ProjectOwnedModel):
    """A private hint to one person: their private record may fill a gap the shared evidence check found.

    Only that person ever sees it. Colleagues' screens don't change, so nothing reveals the record exists.
    """

    evidence_check = models.ForeignKey(EvidenceCheck, on_delete=models.CASCADE, related_name="nudges")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="+")
    need = models.CharField(max_length=200)
    dismissed = models.BooleanField(default=False)


class DuplicateCheck(ProjectOwnedModel):
    """The AI's answer to "is this forward a copy of that email?", so it's asked once per pair."""

    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="+")
    candidate = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="+")
    is_copy = models.BooleanField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["item", "candidate"], name="one_duplicate_check_per_pair")]


class Draft(ProjectOwnedModel):
    """A claim or RFI being written. Private to its author until published to the event.

    The body cites records as [S1], [S2]... and sources maps each key to a record's ID. Publishing checks every cited
    record is shared, and that no text was copied from the author's private records, then issues a fixed version.
    """

    class Kind(models.TextChoices):
        CLAIM = "claim", "Claim"
        RFI = "rfi", "RFI"

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="drafts")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    title = models.CharField(max_length=300)
    body = models.TextField(blank=True)
    sources = models.JSONField(default=dict, blank=True)  # {"S1": "<item id>", ...}
    # The shared document this draft publishes to. Set on first publish, so later publishes add versions.
    document = models.ForeignKey(Item, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
