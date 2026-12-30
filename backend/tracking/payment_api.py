"""Payments: one row per month, anyone on the project can record what happened. Status is worked out, never typed."""
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.response import Response

from projects.access import ProjectAPIView
from records.visibility import visible_items
from records.api import EventActionView, EventDeadlineView
from tracking import health, payments, whats_next
from tracking.checks import run_checks
from tracking.models import Issue, Payment, PaymentLine, PaymentReceipt


class PaymentsView(ProjectAPIView):
    def get(self, request, project_id):
        run_checks(self.project)  # Makes this month's payment.
        rows = Payment.objects.filter(project=self.project).order_by("-month")
        data = [{**payments.data(p), "health": health.of_payment(p)} for p in rows]
        return Response({
            "payments": data, "currency": self.project.currency,
            "overdue_total": sum((row["overdue"] for row in data), payments.ZERO),
            "refused_total": sum((row["refused"] for row in data), payments.ZERO),
            "health": health.averages([row["health"] for row in data]),
            "next": whats_next.for_payments(self.project, request.user),
        })

    def post(self, request, project_id):
        """Add a month by hand. The current ones appear by themselves."""
        month = serializers.DateField().run_validation(request.data.get("month"))
        return Response(payments.data(payments.start_month(request.user, self.project, month)), status=201)


class PaymentFileMixin:
    """Notes and due dates work on a payment as they do on an event."""

    def get_event(self, payment_id, include_binned=False):
        return get_object_or_404(Payment.objects.select_related("file"), pk=payment_id, project=self.project).file


class PaymentNoteView(PaymentFileMixin, EventActionView):
    pass


class PaymentDueDateView(PaymentFileMixin, EventDeadlineView):
    pass


class PaymentView(ProjectAPIView):
    def get(self, request, project_id, payment_id):
        payment = get_object_or_404(Payment, pk=payment_id, project=self.project)
        return Response({**payments.data(payment, full=True), "timeline": payments.timeline(payment, request.user),
                         "next": whats_next.for_payment(payment, request.user)["items"]})


class PaymentActionView(ProjectAPIView):
    """POST payments/<id>/<action>/: statement, statement-received, statement-change, ipc, ipc-remove,
    explain, agreed, interest, claim-late, invoice, invoice-needed, received, close, reopen, refused.
    """

    def post(self, request, project_id, payment_id, action):
        payment = get_object_or_404(Payment, pk=payment_id, project=self.project)
        day = lambda key: serializers.DateField().run_validation(request.data.get(key))  # noqa: E731
        item = None
        if request.data.get("item_id"):
            item = get_object_or_404(visible_items(request.user, self.project), pk=request.data["item_id"])
        if action == "statement":
            payments.record_statement(request.user, payment, day("sent_on"), request.data.get("amount") or None, item)
        elif action == "statement-received":
            payments.statement_received(request.user, payment, day("received_on"))
        elif action == "statement-change":
            received = serializers.DateField(allow_null=True).run_validation(request.data.get("received_on"))
            payments.change_statement(request.user, payment, request.data.get("amount"), day("sent_on"), received)
        elif action == "ipc-remove":
            payments.remove_ipc(request.user, payment)
        elif action == "reopen":
            payments.reopen(request.user, payment)
        elif action == "ipc":
            lines = request.data.get("lines") or []
            if not isinstance(lines, list):
                raise serializers.ValidationError({"lines": "Send a list."})
            payments.record_ipc(request.user, payment, day("certified_on"), request.data.get("certified_amount"), lines)
        elif action == "agreed":
            issue = get_object_or_404(Issue, pk=request.data.get("issue_id"), project=self.project)
            payments.ask_for_agreed(request.user, payment, issue, serializers.BooleanField().run_validation(request.data.get("included")))
        elif action == "interest":
            ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=False).run_validation(request.data.get("late_ids"))
            late = list(Payment.objects.filter(pk__in=ids, project=self.project))
            included = serializers.BooleanField(allow_null=True).run_validation(request.data.get("included"))
            payments.ask_for_interest(request.user, payment, late, included)
        elif action == "claim-late":
            payments.claim_late(request.user, payment)
        elif action == "explain":
            payments.explain_shortfall(request.user, payment, request.data.get("kind"))
        elif action == "invoice":
            payments.record_invoice(request.user, payment, day("sent_on"), item, request.data.get("number"), request.data.get("amount"))
        elif action == "invoice-needed":
            payments.need_invoice(request.user, payment, serializers.BooleanField().run_validation(request.data.get("needed")))
        elif action == "received":
            payments.record_receipt(request.user, payment, day("received_on"), request.data.get("amount"))
        elif action == "close":
            payments.close(request.user, payment)
        elif action == "refused":
            line = get_object_or_404(PaymentLine, pk=request.data.get("line_id"), payment=payment)
            payments.decide_refused(request.user, line, request.data.get("decision"))
        else:
            return Response({"detail": "Unknown action."}, status=404)
        payment.refresh_from_db()
        return Response(payments.data(payment, full=True))


class PaymentReceiptView(ProjectAPIView):
    """Correct or remove money recorded as received."""

    def get_receipt(self, payment_id, receipt_id):
        return get_object_or_404(PaymentReceipt, pk=receipt_id, payment_id=payment_id, project=self.project)

    def patch(self, request, project_id, payment_id, receipt_id):
        on = serializers.DateField().run_validation(request.data.get("received_on"))
        payments.change_receipt(request.user, self.get_receipt(payment_id, receipt_id), on, request.data.get("amount"))
        return Response(status=204)

    def delete(self, request, project_id, payment_id, receipt_id):
        payments.remove_receipt(request.user, self.get_receipt(payment_id, receipt_id))
        return Response(status=204)
