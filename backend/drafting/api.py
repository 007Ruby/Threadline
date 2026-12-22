"""The drafting page's API. A draft is visible only to its author; see each view for the details."""
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework import status as http
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from core.ai import AINotConfigured, AIServiceError, get_provider
from drafting import services
from drafting.models import Draft, DraftComment
from drafting.serializers import draft_data
from drafting.stronger import suggest
from projects.access import ProjectAPIView
from records.models import Event

MAX_UPLOAD_BYTES = 25 * 1024 * 1024


class StartSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=[Draft.Kind.CLAIM, Draft.Kind.RFI])


class EventDraftsView(ProjectAPIView):
    """Write a claim or RFI on an event, and list your own."""

    def get_event(self, event_id):
        return get_object_or_404(Event, pk=event_id, project=self.project, binned_at__isnull=True)

    def get(self, request, project_id, event_id):
        drafts = self.get_event(event_id).drafts.filter(author=request.user).order_by("-created_at")
        return Response([{"id": str(d.pk), "kind": d.kind, "title": d.title, "status": d.status, "created_at": d.created_at} for d in drafts])

    def post(self, request, project_id, event_id):
        serializer = StartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        draft = services.start_draft(request.user, serializer.validated_data["kind"], event=self.get_event(event_id))
        return Response(draft_data(draft, request.user), status=201)


class DraftView(ProjectAPIView):
    def get_draft(self, draft_id):
        # Someone else's draft is "not found", so drafts stay private to their author.
        return get_object_or_404(Draft, pk=draft_id, project=self.project, author=self.request.user)

    def get(self, request, project_id, draft_id):
        version = request.query_params.get("version")
        return Response(draft_data(self.get_draft(draft_id), request.user, int(version) if version and version.isdigit() else None))

    def delete(self, request, project_id, draft_id):
        self.get_draft(draft_id).delete()
        return Response(status=http.HTTP_204_NO_CONTENT)


class FactView(DraftView):
    """Reject a fact, or click again to restore it."""

    def post(self, request, project_id, draft_id, key):
        draft = self.get_draft(draft_id)
        fact = get_object_or_404(draft.facts, key=key)
        services.set_rejected(request.user, fact, bool(request.data.get("rejected")))
        return Response(draft_data(draft, request.user))


class CommentsView(DraftView):
    def post(self, request, project_id, draft_id):
        draft = self.get_draft(draft_id)
        text = str(request.data.get("text") or "").strip()
        if not text or len(text) > 5000:
            raise ValidationError({"text": "Write a comment of up to 5,000 characters."})
        services.add_comment(request.user, draft, text)
        return Response(draft_data(draft, request.user), status=201)


class UploadView(DraftView):
    def post(self, request, project_id, draft_id):
        draft = self.get_draft(draft_id)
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
        comment = get_object_or_404(DraftComment, pk=comment_id, draft=self.get_draft(draft_id))
        try:
            services.remove_comment(request.user, comment)
        except services.NotReady as error:
            raise ValidationError({"detail": str(error)}) from error
        return Response(draft_data(comment.draft, request.user))


class RedraftView(DraftView):
    def post(self, request, project_id, draft_id):
        try:
            draft = services.redraft(request.user, self.get_draft(draft_id))
        except services.NotReady as error:
            raise ValidationError({"detail": str(error)}) from error
        return Response(draft_data(draft, request.user))


class StrongerView(DraftView):
    def post(self, request, project_id, draft_id):
        draft = self.get_draft(draft_id)
        try:
            suggest(draft, get_provider())
        except AINotConfigured as error:
            return Response({"detail": str(error)}, status=503)
        except AIServiceError:
            return Response({"detail": "The AI service didn't respond. Try again in a moment."}, status=502)
        return Response(draft_data(draft, request.user))
