"""What a variation adds to its event. Anyone on the project can record what happened. Its stage is worked out, never typed."""
from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.response import Response

from drafting.models import Publication
from projects.access import ProjectAPIView
from records.models import Event
from tracking import variations
from tracking.models import Payment


class ChangeSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=300, required=False)
    description = serializers.CharField(required=False, allow_blank=True)
    reference = serializers.CharField(max_length=50, required=False, allow_blank=True)
    instructed_on = serializers.DateField(required=False, allow_null=True)


class VariationView(ProjectAPIView):
    def get_variation(self, event_id):
        event = get_object_or_404(Event, pk=event_id, project=self.project, binned_at__isnull=True)
        found = variations.of(event)
        if found is None:
            raise Http404("This event isn't a variation.")
        return found

    def patch(self, request, project_id, event_id):
        """Correct what it's called, its number or when you were told."""
        serializer = ChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(variations.data(variations.change(request.user, self.get_variation(event_id), **serializer.validated_data)))


class VariationActionView(VariationView):
    """POST events/<id>/variation/<action>/: in-writing, price, price-change, answer, order-clear, answer-clear, accept-rest, claim, payment."""

    http_method_names = ["post", "options"]

    def post(self, request, project_id, event_id, action):
        variation, user, given = self.get_variation(event_id), request.user, request.data
        day = lambda key: serializers.DateField().run_validation(given.get(key))  # noqa: E731
        yes = lambda key: serializers.BooleanField().run_validation(given.get(key))  # noqa: E731
        if action == "in-writing":
            variations.set_in_writing(user, variation, yes("in_writing"))
        elif action == "price":
            publication = None
            if given.get("publication_id"):
                publication = get_object_or_404(Publication, pk=given["publication_id"], project=self.project, draft__event=variation.event)
            variations.record_price(user, variation, day("sent_on"), given.get("amount"), given.get("days"), publication=publication)
        elif action == "price-change":
            variations.change_price(user, variation, day("sent_on"), given.get("amount"), given.get("days"))
        elif action == "answer":
            variations.record_answer(user, variation, given.get("answer"), day("answered_on"), given.get("amount"), given.get("days"), note=given.get("note"), number=given.get("number"))
        elif action == "order-clear":
            variations.clear_order(user, variation)
        elif action == "answer-clear":
            variations.clear_answer(user, variation)
        elif action == "accept-rest":
            variations.accept_rest(user, variation, yes("accepted"))
        elif action == "claim":
            variations.claim(user, variation)
        elif action == "payment":
            payment = get_object_or_404(Payment, pk=given.get("payment_id"), project=self.project)
            variations.ask_for(user, payment, variation, yes("included"), part=given.get("part") is True)
        else:
            return Response({"detail": "Unknown action."}, status=404)
        return Response(variations.data(self.get_variation(event_id)))
