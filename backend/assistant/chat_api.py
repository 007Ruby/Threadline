from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle, UserRateThrottle

from assistant.chat import ask
from assistant.models import ChatMessage, ChatThread
from core.ai import AINotConfigured, AIServiceError, get_provider
from projects.access import ProjectAPIView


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

    class Meta:
        model = ChatMessage
        fields = ["id", "role", "content", "created_at", "citations", "rating", "private_in_reach", "unsourced"]


class AskSerializer(serializers.Serializer):
    message = serializers.CharField(max_length=4000)
    thread_id = serializers.UUIDField(required=False, allow_null=True)
    event_ids = serializers.ListField(child=serializers.UUIDField(), required=False, default=list, max_length=5)


def own_threads(project, user):
    # Chats are private to the person who wrote them.
    return ChatThread.objects.filter(project=project, user=user)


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
            thread, reply = ask(request.user, self.project, provider, data["message"], thread=thread, event_ids=data["event_ids"])
        except AINotConfigured as error:
            return Response({"detail": str(error)}, status=503)
        except AIServiceError:
            return Response({"detail": "The AI service didn't respond. Try again in a moment."}, status=502)
        return Response({"thread_id": str(thread.pk), "message": MessageSerializer(reply).data}, status=201)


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
