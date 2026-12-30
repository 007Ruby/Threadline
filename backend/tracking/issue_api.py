"""Issues on an event. Anyone on the project can move one on, settle it or reopen it, with their name kept."""
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.response import Response

from projects.access import ProjectAPIView
from records.models import Event
from records.visibility import visible_items
from core import confirm
from tracking import guards, disputes, issues
from tracking.models import Issue


class StartSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=[Issue.Kind.NOTICE, Issue.Kind.QUESTION])


class EventIssuesView(ProjectAPIView):
    def get(self, request, project_id, event_id):
        event = get_object_or_404(Event, pk=event_id, project=self.project)
        return Response(event_issues(event))

    def post(self, request, project_id, event_id):
        event = get_object_or_404(Event, pk=event_id, project=self.project, binned_at__isnull=True)
        serializer = StartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(issues.data(issues.start(request.user, event, serializer.validated_data["kind"])), status=201)


def event_issues(event):
    found = Issue.objects.filter(event=event).select_related("settled_by").order_by("created_at")
    return {"issues": [issues.data(issue) for issue in found], "all_settled": issues.all_settled(event)}


class IssueActionView(ProjectAPIView):
    """POST issues/<id>/<action>/: aware, claim, settle, reopen, agreed, answer, and for a rejected claim reject,
    dispute and undispute.

    settle, reject, dispute and agreed can carry agreed_days and agreed_amount: what the Engineer agreed, in full or in part.
    """

    @transaction.atomic
    def post(self, request, project_id, issue_id, action):
        issue = get_object_or_404(Issue, pk=issue_id, project=self.project, event__binned_at__isnull=True)
        date = serializers.DateField(required=False, allow_null=True)
        if action in ("settle", "reject", "dispute", "agreed") and ("agreed_days" in request.data or "agreed_amount" in request.data):
            issues.record_agreed(request.user, issue, request.data.get("agreed_days"), request.data.get("agreed_amount"))
        if action == "agreed":
            pass  # Only what was agreed changes.
        elif action == "aware":
            issues.confirm_aware(request.user, issue, serializers.DateField().run_validation(request.data.get("on_date")))
        elif action == "claim":
            wants = serializers.BooleanField().run_validation(request.data.get("wants_claim"))
            issues.decide_claim(request.user, issue, wants)
        elif action == "settle":
            outcome = serializers.ChoiceField(choices=Issue.Outcome.choices).run_validation(request.data.get("outcome"))
            if outcome in (Issue.Outcome.NO_CLAIM_NEEDED, Issue.Outcome.DROPPED):
                confirm.ask(request.user, issue, [guards.left_running(issue.event, "settle")])
            issues.settle(request.user, issue, outcome, date.run_validation(request.data.get("on_date")))
        elif action == "reopen":
            issues.reopen(request.user, issue)
        elif action == "dispute":
            disputes.start(request.user, issue, date.run_validation(request.data.get("on_date")), request.data.get("note"), date.run_validation(request.data.get("rejected_on")))
        elif action == "reject":
            disputes.reject(request.user, issue, serializers.DateField().run_validation(request.data.get("on_date")))
        elif action == "undispute":
            disputes.stop(request.user, issue)
        elif action == "fixed":
            issues.fixed(request.user, issue)
        elif action == "not-fixed":
            issues.not_fixed(request.user, issue)
        elif action == "answer":
            item = None
            if request.data.get("item_id"):
                item = get_object_or_404(visible_items(request.user, self.project), pk=request.data["item_id"])
            issues.answer(request.user, issue, serializers.DateField().run_validation(request.data.get("on_date")), item)
        else:
            return Response({"detail": "Unknown action."}, status=404)
        issue.refresh_from_db()
        return Response(issues.data(issue))
