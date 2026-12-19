from django.conf import settings
from django.db import models
from django.db.models import Q

from core.models import CompanyOwnedModel, ProjectOwnedModel


class Note(ProjectOwnedModel):
    class NoteType(models.TextChoices):
        PREFERENCE = "preference", "Preference"
        CONTRACT_STATEMENT = "contract_statement", "Contract statement"

    class ConflictStatus(models.TextChoices):
        NONE = "none", "No conflict"
        NEEDS_DECISION = "needs_decision", "Needs a decision"
        NOTE_APPLIES = "note_applies", "Note applies"
        CONTRACT_APPLIES = "contract_applies", "Contract applies"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    note_type = models.CharField(max_length=20, choices=NoteType.choices)
    text = models.TextField()
    source_version = models.ForeignKey("contracts.ContractDocumentVersion", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    conflict_status = models.CharField(max_length=20, choices=ConflictStatus.choices, default=ConflictStatus.NONE)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")


class ChatThread(ProjectOwnedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="chat_threads")
    title = models.CharField(max_length=300, blank=True)


class ChatContext(CompanyOwnedModel):
    company_parent = "thread"

    thread = models.ForeignKey(ChatThread, on_delete=models.CASCADE, related_name="context")
    event = models.ForeignKey("records.Event", null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    item = models.ForeignKey("records.Item", null=True, blank=True, on_delete=models.CASCADE, related_name="+")

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(Q(event__isnull=False, item__isnull=True) | Q(event__isnull=True, item__isnull=False)),
                name="context_is_one_event_or_item",
            )
        ]


class ChatMessage(CompanyOwnedModel):
    company_parent = "thread"

    class Role(models.TextChoices):
        USER = "user", "User"
        ASSISTANT = "assistant", "Assistant"

    thread = models.ForeignKey(ChatThread, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=10, choices=Role.choices)
    content = models.TextField()
    rating = models.SmallIntegerField(null=True, blank=True)
    rating_reason = models.TextField(blank=True)
    trace_id = models.CharField(max_length=100, blank=True)
    # The draft document a skill saved from this answer, so its event can be confirmed later.
    draft = models.ForeignKey("records.Item", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # The answer could read records only its asker can see, whether or not it cited them.
    private_in_reach = models.BooleanField(default=False)


class Citation(CompanyOwnedModel):
    """Connects one AI output to one source, so every statement can be checked."""

    chat_message = models.ForeignKey(ChatMessage, null=True, blank=True, on_delete=models.CASCADE, related_name="citations")
    document_version = models.ForeignKey("records.DocumentVersion", null=True, blank=True, on_delete=models.CASCADE, related_name="citations")
    suggestion = models.ForeignKey("records.AISuggestion", null=True, blank=True, on_delete=models.CASCADE, related_name="citations")
    # Key, label and excerpt are copied when the answer is saved, so the citation still
    # shows what the answer relied on if the source is later replaced or deleted.
    key = models.CharField(max_length=10, blank=True, default="")
    # The source is visible only to the person who asked, so the answer shows a lock beside it.
    private = models.BooleanField(default=False)
    label = models.CharField(max_length=500, blank=True, default="")
    excerpt = models.TextField(blank=True, default="")
    chunk = models.ForeignKey("contracts.ContractChunk", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    event = models.ForeignKey("records.Event", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    item = models.ForeignKey("records.Item", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    note = models.ForeignKey(Note, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(chat_message__isnull=False, document_version__isnull=True, suggestion__isnull=True)
                    | Q(chat_message__isnull=True, document_version__isnull=False, suggestion__isnull=True)
                    | Q(chat_message__isnull=True, document_version__isnull=True, suggestion__isnull=False)
                ),
                name="citation_has_one_output",
            ),
            # At most one source. None is allowed once a source is deleted, as the copy remains.
            models.CheckConstraint(
                condition=(
                    Q(chunk__isnull=True, event__isnull=True, item__isnull=True)
                    | Q(chunk__isnull=False, event__isnull=True, item__isnull=True, note__isnull=True)
                    | Q(chunk__isnull=True, event__isnull=False, item__isnull=True, note__isnull=True)
                    | Q(chunk__isnull=True, event__isnull=True, item__isnull=False, note__isnull=True)
                ),
                name="citation_has_at_most_one_source",
            ),
        ]
