import re

from django.http import FileResponse, Http404, HttpResponse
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
from records.claim_pack import NoPublishedClaim, build_claim_pack
from records.visibility import visible_items
from records.drafts import PublishRefused, create_draft, latest_claim, publish, publish_problems, published_for, write_draft
from records.evidence import check_evidence, latest_check, nudges_for
from records.facts import decide_fact, find_facts, refresh_facts
from records.models import AISuggestion, Attachment, Deadline, Draft, Event, EvidenceNudge, Fact, Item, ItemEventLink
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
    DraftCreateSerializer, DraftUpdateSerializer, DuplicateSerializer, LinkSerializer, PrivacySerializer, UnlinkSerializer,
)


class EventListView(ProjectAPIView):
    def get(self, request, project_id):
        events = selectors.events_with_summary(self.project, request.user).order_by("-created_at")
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
            "timeline": selectors.build_timeline(event, request.user),
            "suggested_due_dates": selectors.due_date_suggestions(event, request.user),
            "references": selectors.event_references(event, request.user),
            "facts": selectors.event_facts(event, request.user),
            "evidence_check": latest_check(event),
            # Hints only this person sees: their private records that may fill a gap in the shared check.
            "evidence_nudges": nudges_for(event, request.user),
            "published": published_for(event),
            "has_published_claim": latest_claim(event) is not None,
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
            # A due date is shared with the project, so it can only start from a shared record.
            if not ItemEventLink.objects.filter(event=event, item_id=item_id, unlinked_at__isnull=True, item__private=False).exists():
                raise ValidationError({"source_item_id": "Choose a shared record filed under this event."})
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
            found = find_facts(self.get_event(event_id), get_provider(), request.user)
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
    """Download the event's latest published claim as a Word document and its appendices, in one zip."""

    def post(self, request, project_id, event_id):
        try:
            content, filename = build_claim_pack(request.user, self.get_event(event_id))
        except NoPublishedClaim as error:
            raise ValidationError({"detail": str(error)}) from error
        response = HttpResponse(content, content_type="application/zip")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        response["X-Content-Type-Options"] = "nosniff"
        return response


def draft_data(draft, problems=None):
    """A draft for its author. Cited records are named only if they're still shared or the author's own."""
    seen = visible_items(draft.author, draft.project).filter(pk__in=list(draft.sources.values()))
    titles = {str(pk): title for pk, title in seen.values_list("pk", "title")}
    data = {
        "id": str(draft.pk), "kind": draft.kind, "title": draft.title, "body": draft.body, "updated_at": draft.updated_at,
        "sources": {key: {"id": item_id, "title": titles.get(item_id, "")} for key, item_id in draft.sources.items()},
        "document_id": str(draft.document_id) if draft.document_id else None,
        "versions": draft.document.versions.count() if draft.document_id else 0,
    }
    if problems is not None:
        data["problems"] = problems
    return data


class EventDraftsView(EventDetailView):
    """Your own drafts on this event. Nobody else sees them until you publish."""

    def get(self, request, project_id, event_id):
        event = self.get_event(event_id)
        drafts = event.drafts.filter(author=request.user).order_by("-updated_at")
        return Response([draft_data(draft) for draft in drafts])

    def post(self, request, project_id, event_id):
        serializer = DraftCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        event = self.get_event(event_id)
        if data["write"]:
            try:
                draft = write_draft(request.user, event, data["kind"], get_provider(), data.get("note", ""))
            except AINotConfigured as error:
                return Response({"detail": str(error)}, status=503)
            except AIServiceError:
                return Response({"detail": "The AI service didn't respond. Try again in a moment."}, status=502)
        else:
            draft = create_draft(request.user, event, data["kind"], data.get("title") or f"{data['kind'].upper()}: {event.title}")
        return Response(draft_data(draft), status=201)


class DraftDetailView(ProjectAPIView):
    def get_draft(self, draft_id):
        # Another person's draft is "not found", so drafts stay private to their author.
        return get_object_or_404(Draft, pk=draft_id, project=self.project, author=self.request.user, event__binned_at__isnull=True)

    def get(self, request, project_id, draft_id):
        draft = self.get_draft(draft_id)
        return Response(draft_data(draft, publish_problems(draft)))

    def patch(self, request, project_id, draft_id):
        serializer = DraftUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        draft = self.get_draft(draft_id)
        for field, value in serializer.validated_data.items():
            setattr(draft, field, value)
        draft.save()
        return Response(draft_data(draft))

    def delete(self, request, project_id, draft_id):
        self.get_draft(draft_id).delete()
        return Response(status=http.HTTP_204_NO_CONTENT)


class DraftPublishView(DraftDetailView):
    def post(self, request, project_id, draft_id):
        draft = self.get_draft(draft_id)
        try:
            version = publish(request.user, draft)
        except PublishRefused as error:
            raise ValidationError({"detail": str(error)}) from error
        return Response({**draft_data(draft), "published_version": version.version}, status=201)


class EvidenceNudgeDismissView(ProjectAPIView):
    """Hide a nudge. Only the person it was for can find it."""

    def post(self, request, project_id, nudge_id):
        nudge = get_object_or_404(EvidenceNudge, pk=nudge_id, project=self.project, user=request.user)
        nudge.dismissed = True
        nudge.save(update_fields=["dismissed", "updated_at"])
        return Response(status=http.HTTP_204_NO_CONTENT)


class FactDecisionView(ProjectAPIView):
    def post(self, request, project_id, fact_id):
        fact = get_object_or_404(Fact, pk=fact_id, project=self.project, event__binned_at__isnull=True)
        # A fact from a private record is the owner's alone, and joins the shared sheet only once the record is shared.
        if fact.item.private and fact.item.owner_id != request.user.pk:
            raise Http404
        status = request.data.get("status")
        if status not in Fact.Status.values:
            raise ValidationError({"status": "Choose confirmed, dismissed or suggested."})
        if fact.item.private and status == Fact.Status.CONFIRMED:
            raise ValidationError({"status": "Share the record first. Confirmed facts are shared with the project."})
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
        return Response(selectors.deadline_source(deadline, request.user))


class DeadlineDetailView(ProjectAPIView):
    def patch(self, request, project_id, deadline_id):
        deadline = get_object_or_404(Deadline, pk=deadline_id, event__project=self.project)
        serializer = DeadlineUpdateSerializer(deadline, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        deadline = services.update_deadline(request.user, deadline, **serializer.validated_data)
        return Response(DeadlineSerializer(deadline).data)


class ItemListView(ProjectAPIView):
    """The person's own inbox. Colleagues' items never appear here, shared or not."""

    def get(self, request, project_id):
        items = selectors.inbox_items(self.project, request.user)
        return Response(ItemSerializer(items, many=True, context={"request": request}).data)

    def post(self, request, project_id):
        serializer = ItemWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item = services.create_manual_item(request.user, self.project, **serializer.validated_data)
        found = selectors.inbox_items(self.project, request.user).get(pk=item.pk)
        return Response(ItemSerializer(found, context={"request": request}).data, status=201)


class ItemActionView(ProjectAPIView):
    """Base for item actions. Anyone who can see an item can open it; only its owner can change it."""

    def respond(self, item):
        found = selectors.seen_items(self.project, self.request.user).get(pk=item.pk)
        return Response(ItemSerializer(found, context={"request": self.request}).data)

    def get_item(self, item_id):
        """An item the person can see. One they can't see is \"not found\", so it can't be shown to exist."""
        return get_object_or_404(selectors.seen_items(self.project, self.request.user), pk=item_id)

    def get_own_item(self, item_id):
        item = self.get_item(item_id)
        if item.owner_id != self.request.user.pk:
            raise PermissionDenied("Only the person it belongs to can change where it's filed or who sees it.")
        return item


class ItemDetailView(ItemActionView):
    def get(self, request, project_id, item_id):
        return self.respond(self.get_item(item_id))

    def delete(self, request, project_id, item_id):
        # Only unfiled items are binned, and those are private, so only their owner can bin them.
        try:
            services.bin_item(request.user, self.get_own_item(item_id))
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
        item = get_object_or_404(Item, pk=item_id, project=self.project, owner=request.user, binned_at__isnull=False)
        return self.respond(services.restore_item(request.user, item))


class BinView(ProjectAPIView):
    """Binned events, which managers restore, and the person's own binned items, which they restore themselves."""

    def get(self, request, project_id):
        return Response({
            "can_restore": can_manage(request.user, self.project),
            **selectors.bin_contents(self.project, request.user),
        })


class ItemRelevantView(ItemActionView):
    def post(self, request, project_id, item_id):
        item = services.mark_relevant(request.user, self.get_own_item(item_id))
        # Back in Action required, it gets a fresh event suggestion. Not relevant is off the table.
        suggest_placement(item, relevant_only=True)
        return self.respond(item)


class ItemLinkView(ItemActionView):
    def post(self, request, project_id, item_id):
        serializer = LinkSerializer(data=request.data, context={"project": self.project})
        serializer.is_valid(raise_exception=True)
        item = self.get_own_item(item_id)
        try:
            added = services.file_item(request.user, item, serializer.validated_data["events"], serializer.validated_data["private"])
        except services.CitedByPublished as error:
            raise ValidationError({"detail": str(error)}) from error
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
        try:
            return self.respond(services.unlink_item(request.user, self.get_own_item(item_id), event))
        except services.CitedByPublished as error:
            raise ValidationError({"detail": str(error)}) from error


class ItemNotRelevantView(ItemActionView):
    def post(self, request, project_id, item_id):
        try:
            return self.respond(services.mark_not_relevant(request.user, self.get_own_item(item_id)))
        except services.CitedByPublished as error:
            raise ValidationError({"detail": str(error)}) from error


class ItemDuplicateView(ItemActionView):
    """Mark your copy not needed, because it duplicates an item you can already see."""

    def post(self, request, project_id, item_id):
        item = self.get_own_item(item_id)
        serializer = DuplicateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        original = get_object_or_404(selectors.seen_items(self.project, request.user), pk=serializer.validated_data["of"])
        if original.pk == item.pk:
            raise ValidationError({"of": "Choose a different item."})
        return self.respond(services.mark_duplicate(request.user, item, original))


class ItemPrivacyView(ItemActionView):
    """Keep a filed item private to its owner, or share it with the project."""

    def post(self, request, project_id, item_id):
        serializer = PrivacySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            item = services.set_private(request.user, self.get_own_item(item_id), serializer.validated_data["private"])
        except services.CitedByPublished as error:
            raise ValidationError({"detail": str(error)}) from error
        return self.respond(item)


class BriefView(ProjectAPIView):
    def get(self, request, project_id):
        return Response(selectors.morning_brief(self.project, timezone.now().date(), request.user))


class CalendarView(ProjectAPIView):
    def get(self, request, project_id):
        match = re.fullmatch(r"(\d{4})-(0[1-9]|1[0-2])", request.query_params.get("month", ""))
        if not match:
            raise ValidationError({"month": "Use the format YYYY-MM."})
        return Response(selectors.calendar_month(self.project, int(match[1]), int(match[2]), request.user))
