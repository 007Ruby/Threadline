"""Adding a contract: read the file, let a person check what was read, then use it in place of the last version."""
import hashlib
from dataclasses import asdict

from django.db import transaction
from rest_framework.exceptions import PermissionDenied, ValidationError

from audit.services import record_audit
from contracts.ingest import ParsedChunk, ParsedPart, UnreadablePdf, read_contract
from contracts.models import ContractChunk, ContractDocument, ContractDocumentVersion, ContractPart
from projects.access import can_manage

Status = ContractDocumentVersion.ProcessingStatus
MAX_BYTES = 40 * 1024 * 1024
SHOWN = 6  # Headings shown for each part while checking.


def _new_version(actor, document, data, status, file_path=""):
    previous = document.versions.order_by("-version").first()
    return ContractDocumentVersion.objects.create(
        document=document, version=(previous.version + 1) if previous else 1, file_path=file_path[:500], sha256=hashlib.sha256(data).hexdigest(),
        processing_status=status, uploaded_by=actor,
    )


@transaction.atomic
def ingest_contract(actor, project, pdf_bytes, title, file_path=""):
    """Store a new version of a contract document and use it straight away. The command and the practice data use this.

    Embeddings are added later, when the contract is first searched, so this never needs the AI service.
    """
    document, _ = ContractDocument.objects.get_or_create(project=project, title=title)
    version = _new_version(actor, document, pdf_bytes, Status.PROCESSING, file_path)
    try:
        parsed, _ = read_contract(pdf_bytes)
    except UnreadablePdf as error:
        version.processing_status, version.processing_error = Status.FAILED, str(error)
        version.save()
        record_audit(actor, "contract.ingest_failed", version, error=str(error))
        return version
    return _use(actor, version, parsed)


def _use(actor, version, parsed):
    """Split it into parts and clauses, and put it in place of the version before."""
    document, project, position = version.document, version.document.project, 0
    for part_position, parsed_part in enumerate(parsed, start=1):
        # Parts are matched by name, so a confirmed priority survives a new version.
        part, _ = ContractPart.objects.get_or_create(
            project=project, document=document, name=parsed_part.name[:200], defaults={"position": part_position}
        )
        for parsed_chunk in parsed_part.chunks:
            position += 1
            ContractChunk.objects.create(
                version=version, part=part, position=position, heading=parsed_chunk.heading[:300],
                text=parsed_chunk.text, clause_refs=parsed_chunk.clause_refs,
                clause_ref=parsed_chunk.clause_refs[0] if parsed_chunk.clause_refs else "",
            )
    document.versions.exclude(pk=version.pk).exclude(processing_status=Status.FAILED).update(processing_status=Status.SUPERSEDED, reading={})
    version.processing_status, version.reading = Status.READY, {}
    version.save()
    record_audit(actor, "contract.ingested", version, chunks=position)
    # Suggest the contract dates from the new text. A rule someone confirmed only gains a suggested change.
    from tracking.prefill import start_reading

    start_reading(project)
    return version


# Uploading ---------------------------------------------------------------------------------------------------------

def _manager(actor, project):
    if not can_manage(actor, project):
        raise PermissionDenied("Only a project manager can add a contract, as it changes everyone's due dates. Ask a manager.")


def main_document(project, title="Contract"):
    """The contract itself, as opposed to an amendment. A new upload is its next version."""
    found = ContractDocument.objects.filter(project=project).exclude(doc_type=ContractDocument.DocType.AMENDMENT).order_by("created_at").first()
    return found or ContractDocument.objects.create(project=project, title=title[:300])


def waiting(project):
    """The upload someone still has to check, if there is one."""
    return ContractDocumentVersion.objects.filter(document__project=project, processing_status=Status.CHECKING).select_related("document", "uploaded_by").order_by("-created_at").first()


@transaction.atomic
def upload(actor, project, file):
    """Read an uploaded contract and hold it for checking. Nothing uses it until a manager says so."""
    _manager(actor, project)
    if file is None:
        raise ValidationError({"file": "Choose a file."})
    if file.size > MAX_BYTES:
        raise ValidationError({"file": f"This file is over {MAX_BYTES // (1024 * 1024)} MB. Upload the conditions on their own, without the drawings."})
    data = file.read()
    try:
        parts, report = read_contract(data)
    except UnreadablePdf as error:
        raise ValidationError({"file": str(error)}) from error
    document = main_document(project, file.name.rsplit(".", 1)[0])
    if document.versions.filter(processing_status=Status.READY, sha256=hashlib.sha256(data).hexdigest()).exists():
        raise ValidationError({"file": "This is the contract you're already using."})
    ContractDocumentVersion.objects.filter(document__project=project, processing_status=Status.CHECKING).delete()  # One at a time: the last one wins.
    version = _new_version(actor, document, data, Status.CHECKING, file.name)
    version.reading = {"parts": [asdict(part) for part in parts], "report": {**asdict(report), "warnings": report.warnings}}
    version.save(update_fields=["reading"])
    record_audit(actor, "contract.uploaded", version, file=file.name, clauses=report.clauses)
    return version


@transaction.atomic
def use(actor, project, version):
    """A manager checked it, so it takes the place of the contract before it."""
    _manager(actor, project)
    if version.processing_status != Status.CHECKING:
        raise ValidationError({"detail": "This upload was already used or removed."})
    parsed = [ParsedPart(part["name"], [ParsedChunk(**chunk) for chunk in part["chunks"]]) for part in version.reading["parts"]]
    return _use(actor, version, parsed)


@transaction.atomic
def discard(actor, project, version):
    _manager(actor, project)
    if version.processing_status != Status.CHECKING:
        raise ValidationError({"detail": "This upload was already used or removed."})
    record_audit(actor, "contract.upload_removed", version, file=version.file_path)
    document = version.document
    version.delete()
    if not document.versions.exists():
        document.delete()


def check_data(version):
    """What a person checks: each part with its first headings, the numbers, and anything that looks wrong."""
    report = version.reading.get("report", {})
    return {
        "id": str(version.pk), "file": version.file_path, "uploaded_by": (version.uploaded_by.display_name or version.uploaded_by.username) if version.uploaded_by else "",
        "replaces": version.document.versions.filter(processing_status=Status.READY).exists(),
        "pages": report.get("pages") or None, "clauses": report.get("clauses", 0), "words": report.get("words", 0), "warnings": report.get("warnings", []),
        "parts": [{"name": part["name"], "sections": len(part["chunks"]), "first": [chunk["heading"][:120] for chunk in ([c for c in part["chunks"] if c["clause_refs"]] or part["chunks"])[:SHOWN]]} for part in version.reading.get("parts", [])],
    }
