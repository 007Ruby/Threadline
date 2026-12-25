"""Marking documents as sent and adding milestones. Anyone on the project may, with their name recorded."""
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.response import Response

from drafting.models import Publication
from projects.access import ProjectAPIView
from records.models import Event
from records.visibility import visible_items
from tracking import milestones, sending
from tracking.models import EVENT_MILESTONES, Milestone, SentRecord


class SentSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=SentRecord.Kind.choices, required=False)
    title = serializers.CharField(max_length=300, required=False, allow_blank=True)
    sent_on = serializers.DateField()
    recipient = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    method = serializers.ChoiceField(choices=SentRecord.Method.choices, default=SentRecord.Method.EMAIL)
    received_on = serializers.DateField(required=False, allow_null=True, default=None)
    publication_id = serializers.UUIDField(required=False)
    item_id = serializers.UUIDField(required=False)


def sent_data(sent):
    return {"id": str(sent.pk), "kind": sent.kind, "title": sent.title, "sent_on": sent.sent_on, "received_on": sent.received_on}


class EventSentView(ProjectAPIView):
    def post(self, request, project_id, event_id):
        event = get_object_or_404(Event, pk=event_id, project=self.project, binned_at__isnull=True)
        serializer = SentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        publication = item = None
        if "publication_id" in data:
            publication = get_object_or_404(Publication.objects.select_related("draft"), pk=data["publication_id"], project=self.project)
            kind, title = publication.draft.kind, publication.title
            if kind == "claim" and publication.draft.claim_stage in ("interim", "final"):
                kind = f"{publication.draft.claim_stage}_claim"
        else:
            if "item_id" in data:
                # Your own sent email or uploaded letter, or one you can see on the project.
                item = get_object_or_404(visible_items(request.user, self.project), pk=data["item_id"])
            if "kind" not in data:
                raise serializers.ValidationError({"kind": "Say what kind of document it was."})
            kind, title = data["kind"], data.get("title") or (item.title if item else "")
            if not title:
                raise serializers.ValidationError({"title": "Give the document a title."})
        sent = sending.mark_sent(
            request.user, self.project, kind=kind, title=title, sent_on=data["sent_on"], event=event,
            recipient=data["recipient"], method=data["method"], received_on=data["received_on"], publication=publication, item=item,
        )
        return Response(sent_data(sent), status=201)


class SentView(ProjectAPIView):
    def get_sent(self, sent_id):
        return get_object_or_404(SentRecord, pk=sent_id, project=self.project)

    def patch(self, request, project_id, sent_id):
        field = serializers.DateField(allow_null=True)
        received = field.run_validation(request.data.get("received_on"))
        return Response(sent_data(sending.set_received(request.user, self.get_sent(sent_id), received)))

    def delete(self, request, project_id, sent_id):
        sending.unmark(request.user, self.get_sent(sent_id))
        return Response(status=204)


class MilestoneSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=EVENT_MILESTONES)
    on_date = serializers.DateField()


def milestone_data(milestone):
    return {"id": str(milestone.pk), "kind": milestone.kind, "label": milestone.get_kind_display(), "on_date": milestone.on_date}


class EventMilestonesView(ProjectAPIView):
    def post(self, request, project_id, event_id):
        event = get_object_or_404(Event, pk=event_id, project=self.project, binned_at__isnull=True)
        serializer = MilestoneSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(milestone_data(milestones.add(request.user, event, **serializer.validated_data)), status=201)


class MilestoneView(ProjectAPIView):
    def get_milestone(self, milestone_id):
        return get_object_or_404(Milestone, pk=milestone_id, project=self.project, undone_at__isnull=True)

    def patch(self, request, project_id, milestone_id):
        on_date = serializers.DateField().run_validation(request.data.get("on_date"))
        return Response(milestone_data(milestones.correct(request.user, self.get_milestone(milestone_id), on_date)))

    def delete(self, request, project_id, milestone_id):
        milestones.undo(request.user, self.get_milestone(milestone_id))
        return Response(status=204)
