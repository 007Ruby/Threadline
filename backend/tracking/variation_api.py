"""Variations: anyone on the project can record what happened. What it's waiting for is worked out, never typed."""
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.response import Response

from drafting.models import Publication
from projects.access import ProjectAPIView
from records.api import EventActionView, EventDeadlineView, require_manager
from records.models import AISuggestion, Event
from records.selectors import build_timeline, event_references
from records.services import bin_event
from tracking import trail_api, variation_next, variations
from tracking.checks import check_event
from tracking.models import Payment, SentRecord, Variation
from tracking.trail import extend

K = SentRecord.Kind


class VariationSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=300)
    reference = serializers.CharField(max_length=50, required=False, allow_blank=True, default="")
    description = serializers.CharField(required=False, allow_blank=True, default="")
    instructed_on = serializers.DateField(required=False, allow_null=True, default=None)
    in_writing = serializers.BooleanField(required=False, default=True)
    # Set when it comes from a suggested new event, so filing the email under it counts as following the suggestion.
    suggestion_id = serializers.UUIDField(required=False)


class VariationsView(ProjectAPIView):
    def get(self, request, project_id):
        rows = Variation.objects.filter(project=self.project, file__binned_at__isnull=True).select_related("project", "file", "event", "asked_for_in")
        for row in rows:
            check_event(row.file)
        # Closed ones last, then the most recently instructed first.
        ordered = sorted(rows, key=lambda v: (v.closed_on is None, v.instructed_on or v.created_at.date(), v.created_at), reverse=True)
        return Response({"variations": [variations.data(v) for v in ordered], "next": variation_next.for_variations(self.project, request.user)})

    def post(self, request, project_id):
        serializer = VariationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        suggestion_id = data.pop("suggestion_id", None)
        variation = variations.add(request.user, self.project, **data)
        if suggestion_id:
            AISuggestion.objects.filter(pk=suggestion_id, project=self.project, item__owner=request.user, status=AISuggestion.Status.PENDING).update(event=variation.file)
        return Response(variations.data(variation), status=201)


class OneVariationView(ProjectAPIView):
    def get_variation(self, variation_id, include_binned=False):
        found = Variation.objects.filter(project=self.project).select_related("project", "file", "event", "asked_for_in")
        return get_object_or_404(found if include_binned else found.filter(file__binned_at__isnull=True), pk=variation_id)

    def full(self, variation):
        variation.refresh_from_db()
        check_event(variation.file)
        user = self.request.user
        return Response({
            **variations.data(variation, full=True), "references": event_references(variation.file, user),
            "timeline": extend(variation.file, user, build_timeline(variation.file, user)), "next": variation_next.for_variation(variation, user),
        })


class VariationView(OneVariationView):
    def get(self, request, project_id, variation_id):
        return self.full(self.get_variation(variation_id, include_binned=True))

    def patch(self, request, project_id, variation_id):
        serializer = VariationSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        fields = {key: serializer.validated_data[key] for key in variations.CHANGEABLE if key in request.data}
        return self.full(variations.change(request.user, self.get_variation(variation_id), **fields))

    def delete(self, request, project_id, variation_id):
        """To the Bin, with its records. A manager restores it from there."""
        require_manager(self)
        bin_event(request.user, self.get_variation(variation_id).file)
        return Response(status=204)


class VariationActionView(OneVariationView):
    """POST variations/<id>/<action>/: in-writing, price, price-change, answer, answer-clear, accept-rest, notice-needed, claim, payment, close,
    reopen. claim answers with the event to open.
    """

    def post(self, request, project_id, variation_id, action):
        variation, user, given = self.get_variation(variation_id), request.user, request.data
        day = lambda key: serializers.DateField().run_validation(given.get(key))  # noqa: E731
        yes = lambda key: serializers.BooleanField().run_validation(given.get(key))  # noqa: E731
        if action == "in-writing":
            variations.set_in_writing(user, variation, yes("in_writing"))
        elif action == "price":
            publication = None
            if given.get("publication_id"):
                publication = get_object_or_404(Publication, pk=given["publication_id"], project=self.project, draft__event=variation.file)
            variations.record_price(user, variation, day("sent_on"), given.get("amount"), given.get("days"), publication=publication)
        elif action == "price-change":
            variations.change_price(user, variation, day("sent_on"), given.get("amount"), given.get("days"))
        elif action == "answer":
            variations.record_answer(user, variation, given.get("answer"), day("answered_on"), given.get("amount"), given.get("days"))
        elif action == "answer-clear":
            variations.clear_answer(user, variation)
        elif action == "accept-rest":
            variations.accept_rest(user, variation, yes("accepted"))
        elif action == "notice-needed":
            variations.need_notice(user, variation, yes("needed"))
        elif action == "claim":
            return Response({"event_id": str(variations.claim(user, variation).pk)})
        elif action == "payment":
            payment = get_object_or_404(Payment, pk=given.get("payment_id"), project=self.project)
            variations.ask_for(user, payment, variation, yes("included"))
        elif action in ("close", "reopen"):
            variations.set_closed(user, variation, action == "close")
        else:
            return Response({"detail": "Unknown action."}, status=404)
        return self.full(variation)


class VariationFileMixin:
    """Notes, due dates and sent documents work on a variation as they do on an event."""

    def get_event(self, variation_id, include_binned=False):
        return get_object_or_404(Event.files, variation__pk=variation_id, project=self.project, binned_at__isnull=True)


class VariationNoteView(VariationFileMixin, EventActionView):
    pass


class VariationDueDateView(VariationFileMixin, EventDeadlineView):
    pass


class VariationSentView(VariationFileMixin, trail_api.EventSentView):
    kinds = [K.PRICE, K.CONFIRMATION, K.RFI, K.RESPONSE]
