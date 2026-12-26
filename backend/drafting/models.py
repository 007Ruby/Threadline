"""Claims, RFIs and email responses, all written the same way.

The AI writes a draft straight away. Each version is a list of sections of sentences, and each sentence names the
facts it relies on. A fact is one statement with the exact words it came from: a record, a contract clause, or the
author's own comments. Facts are accepted until the author rejects one; a rejection holds for that draft and every
redraft of it. Nobody edits the text directly: the author rejects facts or adds comments and files, then redrafts,
and only the affected sentences change. Threadline never sends anything.
"""
from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models

from core.models import CompanyOwnedModel, ProjectOwnedModel


class Draft(ProjectOwnedModel):
    class Kind(models.TextChoices):
        NOTICE = "notice", "Notice"
        CLAIM = "claim", "Claim"
        RFI = "rfi", "RFI"
        RESPONSE = "response", "Response"
        SUSPENSION = "suspension", "Notice of suspension"
        TERMINATION = "termination", "Notice of termination"
        PRICE = "price", "Price and time"
        CONFIRMATION = "confirmation", "Confirmation of an instruction"

    class Status(models.TextChoices):
        WRITING = "writing", "Writing"
        READY = "ready", "Ready"
        FAILED = "failed", "Failed"

    kind = models.CharField(max_length=20, choices=Kind.choices)
    # Records the author chose that the document must use. Each is cited at least once.
    required_items = ArrayField(models.UUIDField(), default=list, blank=True)
    # For a claim: detailed, interim or final, from where its issue is. Empty for other kinds.
    claim_stage = models.CharField(max_length=10, blank=True)
    # For a notice of suspension or termination: the reason the author picked from a fixed list.
    notice_reason = models.CharField(max_length=30, blank=True)
    # A claim or RFI belongs to an event; a response belongs to the email it answers.
    event = models.ForeignKey("records.Event", null=True, blank=True, on_delete=models.CASCADE, related_name="drafts")
    item = models.ForeignKey("records.Item", null=True, blank=True, on_delete=models.CASCADE, related_name="drafts")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    title = models.CharField(max_length=300, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.WRITING)
    error = models.CharField(max_length=500, blank=True)
    # While the AI writes, the draft is locked. Each run has its own id, so a late answer from a run that was given up
    # on can never overwrite what came after it.
    writing_run = models.UUIDField(null=True, blank=True)
    writing_since = models.DateTimeField(null=True, blank=True)
    # Responses only: the author decides whether it's a follow-up; the AI may suggest ticking it.
    follow_up = models.BooleanField(default=False)
    follow_up_suggested = models.BooleanField(default=False)
    # The latest "What would make this stronger" suggestions, with the version they were made for.
    stronger = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(event__isnull=False, item__isnull=True) | models.Q(event__isnull=True, item__isnull=False),
                name="draft_has_one_home",
            ),
        ]

    @property
    def locked(self):
        return self.status == self.Status.WRITING

    def current(self):
        return self.versions.order_by("-number").first()


class DraftFact(CompanyOwnedModel):
    """One statement the draft relies on, and the exact words it came from."""

    company_parent = "draft"

    class Source(models.TextChoices):
        RECORD = "record", "Record"
        CLAUSE = "clause", "Contract clause"
        COMMENT = "comment", "Your comments"

    draft = models.ForeignKey(Draft, on_delete=models.CASCADE, related_name="facts")
    key = models.CharField(max_length=10)  # F1, F2...: how sentences refer to it.
    statement = models.CharField(max_length=500)
    quote = models.TextField()
    source = models.CharField(max_length=10, choices=Source.choices)
    item = models.ForeignKey("records.Item", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    chunk = models.ForeignKey("contracts.ContractChunk", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    comment = models.ForeignKey("DraftComment", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # A record only the company's own team has seen. A warning, so it isn't quoted to the other side by accident.
    internal = models.BooleanField(default=False)
    rejected = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["draft", "key"], name="one_fact_key_per_draft")]


class DraftVersion(CompanyOwnedModel):
    """One fixed version of the text. Redrafting adds a version; earlier ones are kept."""

    company_parent = "draft"

    draft = models.ForeignKey(Draft, on_delete=models.CASCADE, related_name="versions")
    number = models.PositiveIntegerField()
    # {"title": "...", "sections": [{"heading": "...", "sentences": [{"id": "S1", "text": "...", "facts": ["F1"]}]}]}
    content = models.JSONField(default=dict)
    # The facts rejected and the comments used when this version was written, so changes since can be found.
    rejected_facts = models.JSONField(default=list)
    comments_used = models.JSONField(default=list)
    # Shown after a draft where context was left out on purpose, such as a response to a private email.
    note = models.CharField(max_length=500, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["draft", "number"], name="one_version_number_per_draft")]


class DraftComment(CompanyOwnedModel):
    """Something the author adds for the next redraft: typed text, or a file they upload."""

    company_parent = "draft"

    draft = models.ForeignKey(Draft, on_delete=models.CASCADE, related_name="comments")
    text = models.TextField(blank=True)
    # An uploaded file: saved as a record on the event, or attached to the email being answered.
    upload_item = models.ForeignKey("records.Item", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    upload_attachment = models.ForeignKey("records.Attachment", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    upload_name = models.CharField(max_length=500, blank=True)


class Publication(ProjectOwnedModel):
    """A published claim, RFI or shared response: fixed text the whole project can read.

    Publishing copies the version, so later redrafts never change it. Links to records that weren't shared when it was
    published are removed, so the published text only ever points at shared records.
    """

    draft = models.ForeignKey(Draft, on_delete=models.PROTECT, related_name="publications")
    number = models.PositiveIntegerField()
    version = models.ForeignKey(DraftVersion, on_delete=models.PROTECT, related_name="+")
    title = models.CharField(max_length=300)
    content = models.JSONField(default=dict)  # The version's sections, with unshared links taken out.
    facts = models.JSONField(default=dict)  # "F1" -> {statement, quote, source, item_id, chunk_id, label, internal}
    cited_items = ArrayField(models.UUIDField(), default=list, blank=True)  # So cited records stay shared.
    published_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    overridden = models.BooleanField(default=False)  # Published despite a privacy warning.
    # "Add the sent version": the document as it was finally sent, kept as a shared record on the event.
    sent_item = models.ForeignKey("records.Item", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["draft", "number"], name="one_publication_number_per_draft")]


class InternalApproval(CompanyOwnedModel):
    """The author's approval to use internal content (emails that stayed inside the company, notes typed into
    Threadline) in one version, before it's downloaded or copied. Kept per version: a redraft needs its own.
    """

    company_parent = "version"

    version = models.OneToOneField(DraftVersion, on_delete=models.CASCADE, related_name="internal_approval")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    facts = models.JSONField(default=list)  # The internal fact keys approved, such as ["F2"].
    # Files attached to internal records that the author chose as appendices. Others never leave Threadline.
    appendix_files = ArrayField(models.UUIDField(), default=list, blank=True)
