from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle, UserRateThrottle

from assistant.chat import ask, draft_state
from assistant.models import ChatMessage, ChatThread
from assistant.skills import SKILLS
from core.ai import AINotConfigured, AIServiceError, get_provider
from projects.access import ProjectAPIView
from records import services as record_services
from records.models import Item
from records.serializers import LinkSerializer


class CitationSerializer(serializers.Serializer):
    key = serializers.CharField()
    label = serializers.CharField()
    excerpt = serializers.CharField()
    kind = serializers.SerializerMethodField()
    event_id = serializers.SerializerMethodField()
    item_id = serializers.UUIDField(allow_null=True)
    chunk_id = serializers.UUIDField(allow_null=True)
    private = serializers.BooleanField()

    def get_kind(self, citation):
        return {"C": "clause", "E": "event", "I": "item", "N": "note"}.get(citation.key[:1], "other")

    def get_event_id(self, citation):
        # An item's link points at the event it currently belongs to.
        if citation.event_id:
            return str(citation.event_id)
        if citation.item_id:
            link = citation.item.event_links.filter(unlinked_at__isnull=True).first()
            return str(link.event_id) if link else None
        return None


class MessageSerializer(serializers.ModelSerializer):
    citations = CitationSerializer(many=True)
    draft = serializers.SerializerMethodField()

    class Meta:
        model = ChatMessage
        fields = ["id", "role", "content", "created_at", "citations", "draft", "rating", "private_in_reach"]

    def get_draft(self, message):
        return draft_state(message.draft)


class AskSerializer(serializers.Serializer):
    message = serializers.CharField(max_length=4000)
    thread_id = serializers.UUIDField(required=False, allow_null=True)
    skill = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    event_ids = serializers.ListField(child=serializers.UUIDField(), required=False, default=list, max_length=5)


def own_threads(project, user):
    # Chats are private to the person who wrote them.
    return ChatThread.objects.filter(project=project, user=user)


class SkillListView(ProjectAPIView):
    def get(self, request, project_id):
        return Response(
            [
                {"key": s.key, "label": s.label, "description": s.description, "needs_event": s.needs_event}
                for s in SKILLS.values()
            ]
        )


class ThreadListView(ProjectAPIView):
    throttle_classes = [UserRateThrottle, ScopedRateThrottle]

    def get_throttles(self):
        # Only asking costs money, so only asking has the stricter chat limit.
        self.throttle_scope = "chat" if self.request.method == "POST" else None
        return super().get_throttles()

    def get(self, request, project_id):
        threads = own_threads(self.project, request.user).order_by("-updated_at")
        return Response([{"id": str(t.pk), "title": t.title, "updated_at": t.updated_at} for t in threads])

    def post(self, request, project_id):
        serializer = AskSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        thread = get_object_or_404(own_threads(self.project, request.user), pk=data["thread_id"]) if data.get("thread_id") else None
        try:
            provider = get_provider()
            thread, reply, draft = ask(
                request.user, self.project, provider, data["message"],
                thread=thread, skill_key=data.get("skill") or None, event_ids=data["event_ids"],
            )
        except AINotConfigured as error:
            return Response({"detail": str(error)}, status=503)
        except AIServiceError:
            return Response({"detail": "The AI service didn't respond. Try again in a moment."}, status=502)
        return Response(
            {"thread_id": str(thread.pk), "message": MessageSerializer(reply).data, "draft": draft_state(draft)}, status=201
        )


class DraftConfirmView(ProjectAPIView):
    """Confirm the event a draft is saved to, the suggested one or another. Only the draft's author can."""

    def post(self, request, project_id, item_id):
        item = get_object_or_404(Item, pk=item_id, project=self.project, type=Item.Type.DOCUMENT, created_by=request.user)
        serializer = LinkSerializer(data=request.data, context={"project": self.project})
        serializer.is_valid(raise_exception=True)
        # Drafts can also be filed under several events.
        record_services.file_item(request.user, item, serializer.validated_data["events"])
        return Response(draft_state(item))


class MessageRatingView(ProjectAPIView):
    """Mark one of your answers helpful, or clear the rating. Not helpful goes through a report instead."""

    def post(self, request, project_id, message_id):
        message = get_object_or_404(
            ChatMessage, pk=message_id, role=ChatMessage.Role.ASSISTANT,
            thread__project=self.project, thread__user=request.user,
        )
        rating = request.data.get("rating")
        if rating not in (1, None):
            raise serializers.ValidationError({"rating": "Use 1 for helpful, or null to clear it."})
        message.rating = rating
        message.save(update_fields=["rating"])
        return Response({"rating": message.rating})


class ThreadDetailView(ProjectAPIView):
    def get(self, request, project_id, thread_id):
        thread = get_object_or_404(own_threads(self.project, request.user), pk=thread_id)
        messages = thread.messages.order_by("created_at").prefetch_related("citations__item__event_links")
        return Response({"id": str(thread.pk), "title": thread.title, "messages": MessageSerializer(messages, many=True).data})
