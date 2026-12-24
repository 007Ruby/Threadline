"""The drafting page's API. A draft is visible only to its author; see each view for the details."""
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework import status as http
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response

from core.ai import AINotConfigured, AIServiceError, get_provider
from drafting import services
from drafting import export, publishing
from drafting.models import Draft, DraftComment, Publication
from drafting.responses import CannotRespond, check_can_respond
from drafting.serializers import draft_data, publication_data
from drafting.stronger import suggest
from projects.access import ProjectAPIView
from records.models import Event, Item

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
    kind = serializers.ChoiceField(choices=[Draft.Kind.CLAIM, Draft.Kind.RFI])


class EventDraftsView(ProjectAPIView):
    """Write a claim or RFI on an event, and list your own."""

    def get_event(self, event_id):
        return get_object_or_404(Event, pk=event_id, project=self.project, binned_at__isnull=True)

    def get(self, request, project_id, event_id):
        """Your claims and RFIs here, and your responses to emails filed here."""
        event = self.get_event(event_id)
        filed = event.item_links.filter(unlinked_at__isnull=True).values("item_id")
        drafts = Draft.objects.filter(project=self.project, author=request.user).filter(
            Q(event=event) | Q(item_id__in=filed)
        ).order_by("-created_at")
        return Response([summary(d) for d in drafts])

    def post(self, request, project_id, event_id):
        serializer = StartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        draft = services.start_draft(request.user, serializer.validated_data["kind"], event=self.get_event(event_id))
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


DOWNLOAD_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


class DownloadView(PublicationView):
    """Download claim: the latest published version as one PDF with appendices, or as a Word copy for editing."""

    def get(self, request, project_id, publication_id):
        publication = self.get_publication(publication_id)
        if publication.draft.kind == Draft.Kind.RESPONSE:
            raise ValidationError({"detail": "Responses are copied as text, not downloaded."})
        kind = request.query_params.get("type", "pdf")  # Not "format": DRF reserves that name.
        if kind not in DOWNLOAD_TYPES:
            raise ValidationError({"type": "Choose pdf or docx."})
        content = export.build_pdf(publication) if kind == "pdf" else export.build_docx(publication)
        response = HttpResponse(content, content_type=DOWNLOAD_TYPES[kind])
        response["Content-Disposition"] = f'attachment; filename="{export.file_name(publication, kind)}"'
        response["X-Content-Type-Options"] = "nosniff"
        return response


class ManifestView(PublicationView):
    """The appendix index, with the files provided separately because they can't become pages."""

    def get(self, request, project_id, publication_id):
        return Response(export.manifest(self.get_publication(publication_id)))
