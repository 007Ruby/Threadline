"""The drafting page's API. A draft is visible only to its author; see each view for the details."""
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework import status as http
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response

from audit.services import record_audit
from core.ai import AINotConfigured, AIServiceError, get_provider
from drafting import approval, export, publishing, services
from drafting.instructions import SUSPENSION_REASONS, TERMINATION_REASONS
from drafting.models import Draft, DraftComment, Publication
from drafting.responses import CannotRespond, check_can_respond
from drafting.serializers import draft_data, publication_data
from drafting.stronger import suggest
from projects.access import ProjectAPIView
from records.models import Event, Item
from records.selectors import visible_links
from records.visibility import links_for_audience
from tracking.models import Payment, Variation

MAX_UPLOAD_BYTES = 25 * 1024 * 1024


class DraftLocked(APIException):
    status_code = 409
    default_code = "draft_locked"


def summary(draft):
    return {
        "id": str(draft.pk), "kind": draft.kind, "title": draft.title, "status": draft.status, "created_at": draft.created_at,
        "follow_up": draft.follow_up, "item_id": str(draft.item_id) if draft.item_id else None,
    }


class StartSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=[Draft.Kind.NOTICE, Draft.Kind.CLAIM, Draft.Kind.RFI])
    # Optional records the document must use. Only the event's shared records, since others may read it.
    required_item_ids = serializers.ListField(child=serializers.UUIDField(), required=False, default=list, max_length=20)


class PaymentStartSerializer(serializers.Serializer):
    """What can be written on a payment. Other notices and claims are on the event that claims for it."""

    kind = serializers.ChoiceField(choices=[Draft.Kind.SUSPENSION, Draft.Kind.TERMINATION])
    reason = serializers.CharField(required=False, allow_blank=True, default="")  # From a fixed list.

    def validate(self, data):
        reasons = {Draft.Kind.SUSPENSION: SUSPENSION_REASONS, Draft.Kind.TERMINATION: TERMINATION_REASONS}[data["kind"]]
        if data["reason"] not in reasons:
            raise serializers.ValidationError({"reason": "Pick the reason from the list."})
        return data


def own_drafts(user, event):
    """Your drafts here, and your responses to emails filed here."""
    filed = event.item_links.filter(unlinked_at__isnull=True).values("item_id")
    drafts = Draft.objects.filter(project=event.project, author=user).filter(Q(event=event) | Q(item_id__in=filed))
    return [summary(d) for d in drafts.order_by("-created_at")]


class PaymentDraftsView(ProjectAPIView):
    """Write a notice of suspension or termination on a payment, and list your drafts there."""

    def get_payment(self, payment_id):
        return get_object_or_404(Payment.objects.select_related("file"), pk=payment_id, project=self.project)

    def get(self, request, project_id, payment_id):
        return Response(own_drafts(request.user, self.get_payment(payment_id).file))

    def post(self, request, project_id, payment_id):
        serializer = PaymentStartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        draft = services.start_draft(request.user, serializer.validated_data["kind"], event=self.get_payment(payment_id).file,
                                     reason=serializer.validated_data["reason"])
        return Response(draft_data(draft, request.user), status=201)


class VariationStartSerializer(serializers.Serializer):
    """What can be written on a variation. Its notice and claim are on the event that claims for it."""

    kind = serializers.ChoiceField(choices=[Draft.Kind.PRICE, Draft.Kind.CONFIRMATION, Draft.Kind.RFI])


class VariationDraftsView(ProjectAPIView):
    """Write a price, a confirmation of what you were told, or an RFI on a variation, and list your drafts there."""

    def get_file(self, variation_id):
        return get_object_or_404(Variation.objects.select_related("file"), pk=variation_id, project=self.project, file__binned_at__isnull=True).file

    def get(self, request, project_id, variation_id):
        return Response(own_drafts(request.user, self.get_file(variation_id)))

    def post(self, request, project_id, variation_id):
        serializer = VariationStartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        draft = services.start_draft(request.user, serializer.validated_data["kind"], event=self.get_file(variation_id))
        return Response(draft_data(draft, request.user), status=201)


class EventDraftsView(ProjectAPIView):
    """Write a claim or RFI on an event, and list your own."""

    def get_event(self, event_id):
        return get_object_or_404(Event, pk=event_id, project=self.project, binned_at__isnull=True)

    def get(self, request, project_id, event_id):
        """Your claims and RFIs here, and your responses to emails filed here."""
        return Response(own_drafts(request.user, self.get_event(event_id)))

    def post(self, request, project_id, event_id):
        serializer = StartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        event = self.get_event(event_id)
        wanted = set(serializer.validated_data["required_item_ids"])
        shared = set(
            visible_links().filter(event=event).filter(links_for_audience()).filter(item_id__in=wanted).values_list("item_id", flat=True)
        )
        if wanted - shared:
            raise ValidationError({"required_item_ids": "Choose from the event's shared records."})
        draft = services.start_draft(request.user, serializer.validated_data["kind"], event=event, required_items=sorted(wanted, key=str))
        return Response(draft_data(draft, request.user), status=201)


class DraftView(ProjectAPIView):
    def get_draft(self, draft_id):
        # Someone else's draft is "not found", so drafts stay private to their author.
        return get_object_or_404(Draft, pk=draft_id, project=self.project, author=self.request.user)

    def get_unlocked_draft(self, draft_id):
        """The draft, refusing with 409 while the AI writes it. A stalled run is given up on first."""
        draft = self.get_draft(draft_id)
        try:
            services.ensure_unlocked(draft)
        except services.Locked as error:
            raise DraftLocked(str(error)) from error
        return draft

    def get(self, request, project_id, draft_id):
        version = request.query_params.get("version")
        draft = services.unlock_if_stalled(self.get_draft(draft_id))
        return Response(draft_data(draft, request.user, int(version) if version and version.isdigit() else None))

    def patch(self, request, project_id, draft_id):
        """Tick or untick Mark as follow-up on a response."""
        draft = self.get_draft(draft_id)
        if draft.kind != Draft.Kind.RESPONSE or not isinstance(request.data.get("follow_up"), bool):
            raise ValidationError({"follow_up": "Only a response can be marked as a follow-up."})
        draft.follow_up = request.data["follow_up"]
        draft.save(update_fields=["follow_up", "updated_at"])
        return Response(draft_data(draft, request.user))

    def delete(self, request, project_id, draft_id):
        draft = self.get_draft(draft_id)
        if draft.publications.exists():
            raise ValidationError({"detail": "A published draft is kept, so its published versions stay readable."})
        draft.delete()
        return Response(status=http.HTTP_204_NO_CONTENT)


class FactView(DraftView):
    """Reject a fact, or click again to restore it."""

    def post(self, request, project_id, draft_id, key):
        draft = self.get_unlocked_draft(draft_id)
        fact = get_object_or_404(draft.facts, key=key)
        services.set_rejected(request.user, fact, bool(request.data.get("rejected")))
        return Response(draft_data(draft, request.user))


class CommentsView(DraftView):
    def post(self, request, project_id, draft_id):
        draft = self.get_unlocked_draft(draft_id)
        text = str(request.data.get("text") or "").strip()
        if not text or len(text) > 5000:
            raise ValidationError({"text": "Write a comment of up to 5,000 characters."})
        services.add_comment(request.user, draft, text)
        return Response(draft_data(draft, request.user), status=201)


class UploadView(DraftView):
    def post(self, request, project_id, draft_id):
        draft = self.get_unlocked_draft(draft_id)
        upload = request.FILES.get("file")
        if upload is None:
            raise ValidationError({"file": "Choose a file."})
        if upload.size > MAX_UPLOAD_BYTES:
            raise ValidationError({"file": "Files can be up to 25 MB."})
        keep_private = str(request.data.get("keep_private", "")).lower() in {"1", "true", "yes"}
        services.add_upload(request.user, draft, upload, keep_private)
        return Response(draft_data(draft, request.user), status=201)


class CommentView(DraftView):
    def delete(self, request, project_id, draft_id, comment_id):
        comment = get_object_or_404(DraftComment, pk=comment_id, draft=self.get_unlocked_draft(draft_id))
        try:
            services.remove_comment(request.user, comment)
        except services.NotReady as error:
            raise ValidationError({"detail": str(error)}) from error
        return Response(draft_data(comment.draft, request.user))


class RedraftView(DraftView):
    def post(self, request, project_id, draft_id):
        try:
            draft = services.redraft(request.user, self.get_unlocked_draft(draft_id))
        except services.NotReady as error:
            raise ValidationError({"detail": str(error)}) from error
        return Response(draft_data(draft, request.user))


class StrongerView(DraftView):
    def post(self, request, project_id, draft_id):
        draft = self.get_unlocked_draft(draft_id)
        try:
            suggest(draft, get_provider())
        except AINotConfigured as error:
            return Response({"detail": str(error)}, status=503)
        except AIServiceError:
            return Response({"detail": "The AI service didn't respond. Try again in a moment."}, status=502)
        return Response(draft_data(draft, request.user))


class ItemResponsesView(ProjectAPIView):
    """Draft a response to an email, filed or not, and list your responses to it."""

    def get_item(self, item_id):
        # Only the owner's own emails: anything else is "not found", like other private items.
        return get_object_or_404(Item, pk=item_id, project=self.project, owner=self.request.user)

    def get(self, request, project_id, item_id):
        drafts = Draft.objects.filter(item=self.get_item(item_id), author=request.user).order_by("-created_at")
        return Response([summary(d) for d in drafts])

    def post(self, request, project_id, item_id):
        item = self.get_item(item_id)
        try:
            check_can_respond(request.user, item)
        except CannotRespond as error:
            raise ValidationError({"detail": str(error)}) from error
        draft = services.start_draft(request.user, Draft.Kind.RESPONSE, item=item)
        return Response(draft_data(draft, request.user), status=201)


class PublishView(DraftView):
    """Publish a claim or RFI, or share a response. Warnings come back with 409 until the author confirms."""

    def post(self, request, project_id, draft_id):
        draft = self.get_unlocked_draft(draft_id)
        share = request.data.get("share_items") or []
        try:
            publication = publishing.publish(
                request.user, draft, override=request.data.get("override") is True,
                share_items=share if isinstance(share, list) else [],
            )
        except publishing.CannotPublish as error:
            raise ValidationError({"detail": str(error)}) from error
        except publishing.NeedsConfirmation as needed:
            return Response({"detail": "Check what will be published.", "warnings": needed.warnings}, status=409)
        return Response(publication_data(publication, request.user), status=201)


class HistoryView(DraftView):
    def get(self, request, project_id, draft_id):
        return Response(publishing.history(self.get_draft(draft_id), request.user))


class EventPublishedView(ProjectAPIView):
    """Published claims, RFIs and shared responses on an event, for everyone on the project."""

    def get(self, request, project_id, event_id):
        event = get_object_or_404(Event, pk=event_id, project=self.project)
        return Response([publication_data(p, request.user, full=False) for p in publishing.published_for(self.project, event)])


class PaymentPublishedView(PaymentDraftsView):
    """The same, on a payment."""

    http_method_names = ["get", "options"]

    def get(self, request, project_id, payment_id):
        file = self.get_payment(payment_id).file
        return Response([publication_data(p, request.user, full=False) for p in publishing.published_for(self.project, file)])


class VariationPublishedView(VariationDraftsView):
    """The same, on a variation."""

    http_method_names = ["get", "options"]

    def get(self, request, project_id, variation_id):
        file = self.get_file(variation_id)
        return Response([publication_data(p, request.user, full=False) for p in publishing.published_for(self.project, file)])


class PublicationView(ProjectAPIView):
    def get_publication(self, publication_id):
        return get_object_or_404(Publication.objects.select_related("draft"), pk=publication_id, project=self.project)

    def get(self, request, project_id, publication_id):
        return Response(publication_data(self.get_publication(publication_id), request.user))


class SentVersionView(PublicationView):
    """Add the sent version: the document as finally sent, saved as a shared record on the event."""

    def post(self, request, project_id, publication_id):
        publication = self.get_publication(publication_id)
        if publication.published_by_id != request.user.pk:
            raise ValidationError({"detail": "Only the person who published this can add the sent version."})
        upload = request.FILES.get("file")
        if upload is None or upload.size > MAX_UPLOAD_BYTES:
            raise ValidationError({"file": "Choose a file of up to 25 MB."})
        try:
            services.add_sent_version(request.user, publication, upload)
        except services.NotReady as error:
            raise ValidationError({"detail": str(error)}) from error
        return Response(publication_data(publication, request.user), status=201)


APPROVAL_QUESTION = "These facts come from internal emails or notes. Do you approve using them here?"


def approval_required(needed):
    """409 with what the approval popup lists. The screen shows it, then tries again once approved."""
    return Response({"detail": APPROVAL_QUESTION, "approval": needed.needed}, status=409)


class ApprovalSerializer(serializers.Serializer):
    facts = serializers.ListField(child=serializers.CharField(max_length=10), max_length=500)
    files = serializers.ListField(child=serializers.UUIDField(), max_length=200, required=False, default=list)


def save_approval(request, version):
    data = ApprovalSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    try:
        rejected = approval.approve(request.user, version, data.validated_data["facts"], data.validated_data["files"])
    except PermissionError as error:
        raise ValidationError({"detail": str(error)}) from error
    except services.Locked as error:
        raise DraftLocked(str(error)) from error
    return Response({"rejected": rejected, **approval.approval_needed(version)})


DOWNLOAD_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


class DownloadView(PublicationView):
    """Download claim: the latest published version as a PDF with appendices, or as a Word file with the same text."""

    def get(self, request, project_id, publication_id):
        publication = self.get_publication(publication_id)
        if publication.draft.kind == Draft.Kind.RESPONSE:
            raise ValidationError({"detail": "Responses are copied as text, not downloaded."})
        kind = request.query_params.get("type", "pdf")  # Not "format": DRF reserves that name.
        if kind not in DOWNLOAD_TYPES:
            raise ValidationError({"type": "Choose pdf or docx."})
        try:
            approval.require_approval(export.latest(publication).version)
        except approval.NeedsApproval as needed:
            return approval_required(needed)
        content = export.build_pdf(publication) if kind == "pdf" else export.build_docx(publication)
        response = HttpResponse(content, content_type=DOWNLOAD_TYPES[kind])
        response["Content-Disposition"] = f'attachment; filename="{export.file_name(publication, kind)}"'
        response["X-Content-Type-Options"] = "nosniff"
        return response


class ManifestView(PublicationView):
    """The appendix index, with the files provided separately because they can't become pages."""

    def get(self, request, project_id, publication_id):
        return Response(export.manifest(self.get_publication(publication_id)))


class DraftApprovalView(DraftView):
    """The approval popup for the draft's latest version: what it lists, and the author's answer."""

    def get(self, request, project_id, draft_id):
        version = self.get_draft(draft_id).current()
        if version is None:
            raise ValidationError({"detail": "Wait until the draft is written."})
        return Response(approval.approval_needed(version))

    def post(self, request, project_id, draft_id):
        version = self.get_unlocked_draft(draft_id).current()
        if version is None:
            raise ValidationError({"detail": "Wait until the draft is written."})
        return save_approval(request, version)


class PublicationApprovalView(PublicationView):
    """The same, for the version a published claim or RFI downloads (always the latest published one)."""

    def get(self, request, project_id, publication_id):
        return Response(approval.approval_needed(export.latest(self.get_publication(publication_id)).version))

    def post(self, request, project_id, publication_id):
        return save_approval(request, export.latest(self.get_publication(publication_id)).version)


class CopyView(DraftView):
    """Copy text: the latest version as plain text, given only once its internal content is approved."""

    def get(self, request, project_id, draft_id):
        version = self.get_draft(draft_id).current()
        if version is None:
            raise ValidationError({"detail": "Wait until the draft is written."})
        try:
            approval.require_approval(version)
        except approval.NeedsApproval as needed:
            return approval_required(needed)
        record_audit(request.user, "draft.copied", version.draft, version=version.number)
        return Response({"text": export.plain_text(version.content)})
