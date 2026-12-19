import re

from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status as http
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from core.ai import AINotConfigured, AIServiceError, get_provider
from core.background import run_after_commit
from projects.access import ProjectAPIView, can_manage
from records.due_dates import refresh_due_dates, suggest_due_dates
from records import selectors, services
from records.claim_pack import build_claim_pack
from records.evidence import check_evidence, latest_check
from records.facts import decide_fact, find_facts, refresh_facts
from records.models import AISuggestion, Attachment, Deadline, Event, Fact, Item, ItemEventLink
from records.triage import suggest_placement
from records.serializers import (
    DeadlineCreateSerializer,
    DeadlineSerializer,
    DeadlineUpdateSerializer,
    DueDateChangesSerializer,
    EventCreateSerializer,
    EventSerializer,
    EventSummarySerializer,
    ItemSerializer,
    ItemWriteSerializer,
    LinkSerializer, UnlinkSerializer,
)


class EventListView(ProjectAPIView):
    def get(self, request, project_id):
        events = selectors.events_with_summary(self.project).order_by("-created_at")
        return Response(EventSummarySerializer(events, many=True).data)

    def post(self, request, project_id):
        serializer = EventCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        suggestion = None
        if "suggestion_id" in data:
            suggestion = AISuggestion.objects.filter(
                pk=data.pop("suggestion_id"), project=self.project,
                type=AISuggestion.Type.NEW_EVENT, status=AISuggestion.Status.PENDING,
            ).first()
            if suggestion is None:
                raise ValidationError({"suggestion_id": "This suggestion doesn't exist or was already decided."})
        event = services.create_event(request.user, self.project, from_suggestion=suggestion, **data)
        return Response(EventSerializer(event).data, status=201)


def require_manager(view):
    """Moving things to the Bin and back is for project managers only."""
    if not can_manage(view.request.user, view.project):
        raise PermissionDenied("Only project managers can move things to the Bin or restore them.")


class EventDetailView(ProjectAPIView):
    def get_event(self, event_id, include_binned=False):
        # A binned event can be opened from the Bin, but nothing can be added to it until it's restored.
        events = Event.objects.filter(project=self.project)
        if not include_binned:
            events = events.filter(binned_at__isnull=True)
        return get_object_or_404(events, pk=event_id)

    def get(self, request, project_id, event_id):
        event = self.get_event(event_id, include_binned=True)
        return Response({
            **EventSerializer(event).data,
            "timeline": selectors.build_timeline(event),
            "suggested_due_dates": selectors.due_date_suggestions(event),
            "references": selectors.event_references(event),
            "facts": selectors.event_facts(event),
            "evidence_check": latest_check(event),
        })

    def patch(self, request, project_id, event_id):
        serializer = EventSerializer(self.get_event(event_id), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        event = services.update_event(request.user, serializer.instance, **serializer.validated_data)
        return Response(EventSerializer(event).data)

    def delete(self, request, project_id, event_id):
        require_manager(self)
        services.bin_event(request.user, self.get_event(event_id))
        return Response(status=http.HTTP_204_NO_CONTENT)


class EventRestoreView(EventDetailView):
    def post(self, request, project_id, event_id):
        require_manager(self)
        event = get_object_or_404(Event, pk=event_id, project=self.project, binned_at__isnull=False)
        return Response(EventSerializer(services.restore_event(request.user, event)).data)


class EventActionView(EventDetailView):
    def post(self, request, project_id, event_id):
        serializer = ItemWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        event = self.get_event(event_id)
        services.record_action(request.user, event, **serializer.validated_data)
        # An action such as a notice can start a contract period, so look for new due dates.
        run_after_commit(refresh_due_dates, str(event.pk))
        return Response(status=201)


class EventDeadlineView(EventDetailView):
    def post(self, request, project_id, event_id):
        serializer = DeadlineCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        event = self.get_event(event_id)
        data = dict(serializer.validated_data)
        if "source_item_id" in data:
            item_id = data.pop("source_item_id")
            if not ItemEventLink.objects.filter(event=event, item_id=item_id, unlinked_at__isnull=True).exists():
                raise ValidationError({"source_item_id": "Choose a record filed under this event."})
            data["source_item"] = Item.objects.get(pk=item_id)
        deadline = services.add_deadline(request.user, event, **data)
        return Response(DeadlineSerializer(deadline).data, status=201)


class EventDueDateCheckView(EventDetailView):
    """Ask the AI for due dates now, rather than waiting for the next filed record."""

    def post(self, request, project_id, event_id):
        try:
            created = suggest_due_dates(self.get_event(event_id), get_provider())
        except AINotConfigured as error:
            return Response({"detail": str(error)}, status=503)
        except AIServiceError:
            return Response({"detail": "The AI service didn't respond. Try again in a moment."}, status=502)
        return Response({"found": len(created)})


class EventFactFindView(EventDetailView):
    """Read the event's records for facts now, including ones filed before facts were found."""

    def post(self, request, project_id, event_id):
        try:
            found = find_facts(self.get_event(event_id), get_provider())
        except AINotConfigured as error:
            return Response({"detail": str(error)}, status=503)
        return Response({"found": found})


class EventEvidenceCheckView(EventDetailView):
    """Ask the AI what a claim on this event still needs."""

    def post(self, request, project_id, event_id):
        event = self.get_event(event_id)
        try:
            check_evidence(request.user, event, get_provider())
        except AINotConfigured as error:
            return Response({"detail": str(error)}, status=503)
        except AIServiceError:
            return Response({"detail": "The AI service didn't respond. Try again in a moment."}, status=502)
        return Response(latest_check(event))


class EventClaimPackView(EventDetailView):
    """Download the event's claim pack: a Word claim and its appendices, in one zip."""

    def post(self, request, project_id, event_id):
        content, filename = build_claim_pack(request.user, self.get_event(event_id))
        response = HttpResponse(content, content_type="application/zip")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        response["X-Content-Type-Options"] = "nosniff"
        return response


class FactDecisionView(ProjectAPIView):
    def post(self, request, project_id, fact_id):
        fact = get_object_or_404(Fact, pk=fact_id, project=self.project, event__binned_at__isnull=True)
        status = request.data.get("status")
        if status not in Fact.Status.values:
            raise ValidationError({"status": "Choose confirmed, dismissed or suggested."})
        return Response(selectors.fact_data(decide_fact(request.user, fact, status)))


class DueDateSuggestionView(ProjectAPIView):
    def get_suggestion(self, suggestion_id):
        return get_object_or_404(
            AISuggestion, pk=suggestion_id, project=self.project,
            type=AISuggestion.Type.DUE_DATE, status=AISuggestion.Status.PENDING,
        )


class DueDateConfirmView(DueDateSuggestionView):
    def post(self, request, project_id, suggestion_id):
        serializer = DueDateChangesSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        deadline = services.confirm_due_date(request.user, self.get_suggestion(suggestion_id), **serializer.validated_data)
        return Response(DeadlineSerializer(deadline).data, status=201)


class DueDateDismissView(DueDateSuggestionView):
    def post(self, request, project_id, suggestion_id):
        reason = str(request.data.get("reason", ""))[:1000]
        services.dismiss_due_date(request.user, self.get_suggestion(suggestion_id), reason)
        return Response(status=204)


class DeadlineSourceView(ProjectAPIView):
    def get(self, request, project_id, deadline_id):
        deadline = get_object_or_404(
            Deadline.objects.select_related("event", "confirmed_by", "suggestion", "source_item"),
            pk=deadline_id, event__project=self.project,
        )
        return Response(selectors.deadline_source(deadline))


class DeadlineDetailView(ProjectAPIView):
    def patch(self, request, project_id, deadline_id):
        deadline = get_object_or_404(Deadline, pk=deadline_id, event__project=self.project)
        serializer = DeadlineUpdateSerializer(deadline, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        deadline = services.update_deadline(request.user, deadline, **serializer.validated_data)
        return Response(DeadlineSerializer(deadline).data)


class ItemListView(ProjectAPIView):
    def get(self, request, project_id):
        return Response(ItemSerializer(selectors.inbox_items(self.project), many=True).data)

    def post(self, request, project_id):
        serializer = ItemWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item = services.create_manual_item(request.user, self.project, **serializer.validated_data)
        return Response(ItemSerializer(selectors.inbox_items(self.project).get(pk=item.pk)).data, status=201)


class ItemActionView(ProjectAPIView):
    """Base for item actions: finds the item in this project and returns its new state."""

    def respond(self, item):
        return Response(ItemSerializer(selectors.inbox_items(self.project).get(pk=item.pk)).data)

    def get_item(self, item_id):
        return get_object_or_404(selectors.inbox_items(self.project), pk=item_id)


class ItemDetailView(ItemActionView):
    def get(self, request, project_id, item_id):
        return self.respond(self.get_item(item_id))

    def delete(self, request, project_id, item_id):
        require_manager(self)
        try:
            services.bin_item(request.user, self.get_item(item_id))
        except services.StillFiled as error:
            raise ValidationError({"detail": str(error)}) from error
        return Response(status=http.HTTP_204_NO_CONTENT)


class AttachmentDownloadView(ItemActionView):
    """Download an attachment as it arrived. Always as a download, never shown in the page, so a file can't run code."""

    def get(self, request, project_id, item_id, attachment_id):
        item = self.get_item(item_id)
        attachment = get_object_or_404(Attachment, pk=attachment_id, item=item)
        response = FileResponse(attachment.file.open("rb"), as_attachment=True, filename=attachment.filename)
        response["Content-Type"] = "application/octet-stream"
        response["X-Content-Type-Options"] = "nosniff"
        return response


class ItemRestoreView(ItemActionView):
    def post(self, request, project_id, item_id):
        require_manager(self)
        item = get_object_or_404(Item, pk=item_id, project=self.project, binned_at__isnull=False)
        return self.respond(services.restore_item(request.user, item))


class BinView(ProjectAPIView):
    """Everything in the project's Bin, newest first. Any member can look; managers restore."""

    def get(self, request, project_id):
        return Response({
            "can_restore": can_manage(request.user, self.project),
            **selectors.bin_contents(self.project),
        })


class ItemRelevantView(ItemActionView):
    def post(self, request, project_id, item_id):
        item = services.mark_relevant(request.user, self.get_item(item_id))
        # Back in Action required, it gets a fresh event suggestion. Not relevant is off the table.
        suggest_placement(item, relevant_only=True)
        return self.respond(item)


class ItemLinkView(ItemActionView):
    def post(self, request, project_id, item_id):
        serializer = LinkSerializer(data=request.data, context={"project": self.project})
        serializer.is_valid(raise_exception=True)
        item = self.get_item(item_id)
        added = services.file_item(request.user, item, serializer.validated_data["events"])
        # A newly filed record may start a contract period, and holds facts about the event, so read it for both.
        for event in added:
            run_after_commit(refresh_due_dates, str(event.pk))
            run_after_commit(refresh_facts, str(event.pk), str(item.pk))
        return self.respond(item)


class ItemUnlinkView(ItemActionView):
    def post(self, request, project_id, item_id):
        serializer = UnlinkSerializer(data=request.data, context={"project": self.project})
        serializer.is_valid(raise_exception=True)
        event = serializer.validated_data.get("event_id")
        return self.respond(services.unlink_item(request.user, self.get_item(item_id), event))


class ItemNotRelevantView(ItemActionView):
    def post(self, request, project_id, item_id):
        return self.respond(services.mark_not_relevant(request.user, self.get_item(item_id)))


class BriefView(ProjectAPIView):
    def get(self, request, project_id):
        return Response(selectors.morning_brief(self.project, timezone.now().date()))


class CalendarView(ProjectAPIView):
    def get(self, request, project_id):
        match = re.fullmatch(r"(\d{4})-(0[1-9]|1[0-2])", request.query_params.get("month", ""))
        if not match:
            raise ValidationError({"month": "Use the format YYYY-MM."})
        return Response(selectors.calendar_month(self.project, int(match[1]), int(match[2])))
