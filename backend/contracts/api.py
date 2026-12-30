from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from audit.services import record_audit
from contracts import services
from contracts.models import ContractDocumentVersion, ContractPart
from contracts.search import current_chunks, current_parts
from projects.access import ProjectAPIView, can_manage


class PartSerializer(serializers.ModelSerializer):
    document = serializers.CharField(source="document.title")

    class Meta:
        model = ContractPart
        fields = ["id", "name", "document", "precedence_rank"]


class ContractView(ProjectAPIView):
    def get(self, request, project_id):
        parts = current_parts(self.project)
        versions = ContractDocumentVersion.objects.filter(document__project=self.project).exclude(
            processing_status__in=[ContractDocumentVersion.ProcessingStatus.SUPERSEDED, ContractDocumentVersion.ProcessingStatus.CHECKING]
        )
        manages = can_manage(request.user, self.project)
        checking = services.waiting(self.project) if manages else None
        return Response(
            {
                "parts": PartSerializer(parts.order_by("precedence_rank", "document__title", "position"), many=True).data,
                "documents": [
                    {"title": v.document.title, "version": v.version, "status": v.processing_status, "error": v.processing_error}
                    for v in versions.select_related("document")
                ],
                "can_manage": manages,
                "to_check": services.check_data(checking) if checking else None,
            }
        )


class ContractTextView(ProjectAPIView):
    """The current contract's text, part by part in document order, for reading and linking to clauses."""

    def get(self, request, project_id):
        parts = {}
        chunks = current_chunks(self.project).order_by("part__position", "position")
        for chunk in chunks:
            part = chunk.part
            key = part.pk if part else None
            entry = parts.setdefault(key, {
                "id": str(part.pk) if part else None,
                "name": part.name if part else "Contract",
                "precedence_rank": part.precedence_rank if part else None,
                "chunks": [],
            })
            entry["chunks"].append(
                {"id": str(chunk.pk), "heading": chunk.heading, "clause_refs": chunk.clause_refs, "text": chunk.text}
            )
        return Response({"parts": list(parts.values())})


class PartOrderView(ProjectAPIView):
    """Set the priority order. Listed parts get ranks 1, 2, 3 and so on. Unlisted parts become unconfirmed."""

    @transaction.atomic
    def post(self, request, project_id):
        if not can_manage(request.user, self.project):
            raise PermissionDenied
        ids = request.data.get("part_ids")
        parts = {str(part.pk): part for part in ContractPart.objects.filter(project=self.project)}
        if not isinstance(ids, list) or len(set(ids)) != len(ids) or not set(ids) <= set(parts):
            raise ValidationError({"part_ids": "List each of this project's parts at most once."})
        ContractPart.objects.filter(project=self.project).update(precedence_rank=None, rank_confirmed_by=None)
        for rank, part_id in enumerate(ids, start=1):
            ContractPart.objects.filter(pk=part_id).update(precedence_rank=rank, rank_confirmed_by=request.user)
        record_audit(request.user, "contract.priority_set", self.project, order=[parts[part_id].name for part_id in ids])
        return Response(status=204)


class ContractUploadView(ProjectAPIView):
    """A manager uploads a PDF or Word file. It's read and shown, and nothing uses it yet."""

    parser_classes = [MultiPartParser]

    def post(self, request, project_id):
        version = services.upload(request.user, self.project, request.FILES.get("file"), amendment=request.data.get("kind") == "amendment", event_id=request.data.get("event_id") or None)
        return Response(services.check_data(version), status=201)


class ContractCheckView(ProjectAPIView):
    """POST contract/uploads/<id>/<use|discard>/ once a manager has checked what was read."""

    def post(self, request, project_id, version_id, action):
        version = get_object_or_404(ContractDocumentVersion, pk=version_id, document__project=self.project)
        if action not in ("use", "discard"):
            return Response({"detail": "Unknown action."}, status=404)
        if action == "use":
            services.use(request.user, self.project, version, signed_on=request.data.get("signed_on"), signed=request.data.get("signed") is True)
        else:
            services.discard(request.user, self.project, version)
        return Response(status=204)
