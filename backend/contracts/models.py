from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models
from pgvector.django import HnswIndex, VectorField

from core.ai import EMBEDDING_DIMENSIONS
from core.models import CompanyOwnedModel, ProjectOwnedModel


class ContractDocument(ProjectOwnedModel):
    class DocType(models.TextChoices):
        PARTICULAR_CONDITIONS = "particular_conditions", "Particular Conditions"
        GENERAL_CONDITIONS = "general_conditions", "General Conditions"
        SPECIFICATION = "specification", "Specification"
        AMENDMENT = "amendment", "Amendment"
        OTHER = "other", "Other"

    doc_type = models.CharField(max_length=30, choices=DocType.choices, default=DocType.OTHER)
    title = models.CharField(max_length=300)
    # An amendment only: the day both sides signed it, and the event it came from, if there is one.
    signed_on = models.DateField(null=True, blank=True)
    event = models.ForeignKey("records.Event", null=True, blank=True, on_delete=models.SET_NULL, related_name="amendments")


class ContractPart(ProjectOwnedModel):
    """A section with its own priority, such as Particular Conditions.

    Priority is data the user confirms, never a fixed rule, because contracts differ.
    """

    document = models.ForeignKey(ContractDocument, on_delete=models.CASCADE, related_name="parts")
    name = models.CharField(max_length=200)
    position = models.PositiveIntegerField(help_text="Order within the document.")
    precedence_rank = models.PositiveIntegerField(null=True, blank=True, help_text="1 takes priority. Empty means not confirmed.")
    rank_confirmed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(
                fields=["project", "precedence_rank"],
                condition=models.Q(precedence_rank__isnull=False),
                name="unique_part_precedence_per_project",
            ),
            models.UniqueConstraint(fields=["document", "name"], name="unique_part_name_per_document"),
        ]


class ContractDocumentVersion(CompanyOwnedModel):
    company_parent = "document"

    class ProcessingStatus(models.TextChoices):
        PENDING = "pending", "Waiting to be processed"
        PROCESSING = "processing", "Processing"
        CHECKING = "checking", "Read, waiting for someone to check it"
        READY = "ready", "Ready"
        FAILED = "failed", "Could not be read"
        SUPERSEDED = "superseded", "Replaced by a newer version"

    document = models.ForeignKey(ContractDocument, on_delete=models.CASCADE, related_name="versions")
    version = models.PositiveIntegerField(default=1)
    file_path = models.CharField(max_length=500)
    sha256 = models.CharField(max_length=64)
    processing_status = models.CharField(max_length=12, choices=ProcessingStatus.choices, default=ProcessingStatus.PENDING)
    processing_error = models.TextField(blank=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    # What was read, kept only until someone checks it: the parts and their clauses, and how well it went.
    reading = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["document", "version"], name="unique_contract_version")]


class ContractChunk(CompanyOwnedModel):
    company_parent = "version"

    version = models.ForeignKey(ContractDocumentVersion, on_delete=models.CASCADE, related_name="chunks")
    part = models.ForeignKey(ContractPart, null=True, on_delete=models.CASCADE, related_name="chunks")
    position = models.PositiveIntegerField(default=0, help_text="Order within the version.")
    clause_ref = models.CharField(max_length=100, blank=True)
    # Every sub-clause number the chunk covers, such as ["14.6", "14.9"]. Links amendments to originals.
    clause_refs = ArrayField(models.CharField(max_length=20), default=list, blank=True)
    heading = models.CharField(max_length=300, blank=True)
    text = models.TextField()
    embedding = VectorField(dimensions=EMBEDDING_DIMENSIONS, null=True)

    class Meta:
        indexes = [
            HnswIndex(
                name="chunk_embedding_idx",
                fields=["embedding"],
                m=16,
                ef_construction=64,
                opclasses=["vector_cosine_ops"],
            )
        ]
