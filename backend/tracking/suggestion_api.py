"""Today and suggestion cards. Cards are built from shared records, so anyone on the project can decide them."""
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.response import Response

from projects.access import ProjectAPIView
from records.models import AISuggestion, Event
from tracking import suggestions, whats_next
from tracking.today import today_for


class TodayView(ProjectAPIView):
    def get(self, request, project_id):
        return Response(today_for(self.project, request.user))


class EventNextView(ProjectAPIView):
    """What's next on an event. An empty list is normal: not every event needs something."""

    def get(self, request, project_id, event_id):
        return Response(whats_next.for_event(get_object_or_404(Event, pk=event_id, project=self.project), request.user))


class SuggestionActionView(ProjectAPIView):
    """POST suggestions/<id>/<action>/: accept, edit, undo-edit, dismiss, remind."""

    def post(self, request, project_id, suggestion_id, action):
        suggestion = get_object_or_404(AISuggestion, pk=suggestion_id, project=self.project, type__in=suggestions.CARD_TYPES)
        if not suggestions.visible_sources(suggestion, request.user) and suggestion.sources:
            return Response(status=404)  # Built on records this person can't see.
        result = {}
        if action == "accept":
            ticked = request.data.get("ticked")
            result = suggestions.accept(request.user, suggestion, ticked if isinstance(ticked, list) else None, request.data.get("form"))
        elif action == "edit":
            changes = request.data.get("values")
            if not isinstance(changes, dict):
                raise serializers.ValidationError({"values": "Send the changed values."})
            suggestions.edit(request.user, suggestion, changes)
        elif action == "undo-edit":
            suggestions.undo_edit(request.user, suggestion)
        elif action == "dismiss":
            done_on = serializers.DateField(required=False, allow_null=True).run_validation(request.data.get("done_on"))
            suggestions.dismiss(request.user, suggestion, request.data.get("reason"), done_on)
        elif action == "remind":
            suggestions.remind_later(request.user, suggestion, request.data.get("choice"))
        else:
            return Response({"detail": "Unknown action."}, status=404)
        suggestion.refresh_from_db()
        return Response({**result, "card": suggestions.card(suggestion, request.user)})
