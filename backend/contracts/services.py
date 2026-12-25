import hashlib

from django.db import transaction

from audit.services import record_audit
from contracts.ingest import UnreadablePdf, parse_contract
from contracts.models import ContractChunk, ContractDocument, ContractDocumentVersion, ContractPart


@transaction.atomic
def ingest_contract(actor, project, pdf_bytes, title, file_path=""):
    """Store a new version of a contract document and split it into parts and chunks.

    Embeddings are added later, when the contract is first searched, so this never needs the AI service.
    """
    document, _ = ContractDocument.objects.get_or_create(project=project, title=title)
    previous = document.versions.order_by("-version").first()
    version = ContractDocumentVersion.objects.create(
        document=document,
        version=(previous.version + 1) if previous else 1,
        file_path=file_path,
        sha256=hashlib.sha256(pdf_bytes).hexdigest(),
        processing_status=ContractDocumentVersion.ProcessingStatus.PROCESSING,
    )
    try:
        parsed = parse_contract(pdf_bytes)
    except UnreadablePdf as error:
        version.processing_status = ContractDocumentVersion.ProcessingStatus.FAILED
        version.processing_error = str(error)
        version.save()
        record_audit(actor, "contract.ingest_failed", version, error=str(error))
        return version

    position = 0
    for part_position, parsed_part in enumerate(parsed, start=1):
        # Parts are matched by name, so a confirmed priority survives a new version.
        part, _ = ContractPart.objects.get_or_create(
            project=project, document=document, name=parsed_part.name, defaults={"position": part_position}
        )
        for parsed_chunk in parsed_part.chunks:
            position += 1
            ContractChunk.objects.create(
                version=version, part=part, position=position, heading=parsed_chunk.heading,
                text=parsed_chunk.text, clause_refs=parsed_chunk.clause_refs,
                clause_ref=parsed_chunk.clause_refs[0] if parsed_chunk.clause_refs else "",
            )
    document.versions.exclude(pk=version.pk).update(
        processing_status=ContractDocumentVersion.ProcessingStatus.SUPERSEDED
    )
    version.processing_status = ContractDocumentVersion.ProcessingStatus.READY
    version.save()
    record_audit(actor, "contract.ingested", version, chunks=position)
    # Suggest the contract dates from the new text. A rule someone confirmed only gains a suggested change.
    from core.background import run_after_commit
    from tracking.prefill import prefill_contract_dates

    run_after_commit(prefill_contract_dates, project.pk)
    return version
