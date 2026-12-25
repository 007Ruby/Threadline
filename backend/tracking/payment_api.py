"""Payments: one row per month, anyone on the project can record what happened. Status is worked out, never typed."""
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.response import Response

from projects.access import ProjectAPIView
from records.visibility import visible_items
from tracking import payments
from tracking.checks import run_checks
from tracking.models import Payment, PaymentLine


class PaymentsView(ProjectAPIView):
    def get(self, request, project_id):
        run_checks(self.project)  # Makes this month's payment once the statement date is confirmed.
        rows = Payment.objects.filter(project=self.project).order_by("-month")
        data = [payments.data(p) for p in rows]
        return Response({
            "payments": data, "currency": self.project.currency,
            "overdue_total": sum((row["overdue"] for row in data), payments.ZERO),
            "refused_total": sum((row["refused"] for row in data), payments.ZERO),
            "statement_date_confirmed": payments.contract_dates.for_due_date(self.project, "monthly_statement") is not None,
        })


class PaymentView(ProjectAPIView):
    def get(self, request, project_id, payment_id):
        payment = get_object_or_404(Payment, pk=payment_id, project=self.project)
        return Response({**payments.data(payment, full=True), "timeline": payments.timeline(payment, request.user)})


class PaymentActionView(ProjectAPIView):
    """POST payments/<id>/<action>/: statement, statement-received, ipc, invoice, received, close, refused, event."""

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
        elif action == "ipc":
            lines = request.data.get("lines") or []
            if not isinstance(lines, list):
                raise serializers.ValidationError({"lines": "Send a list."})
            payments.record_ipc(request.user, payment, day("certified_on"), request.data.get("certified_amount"), lines)
        elif action == "invoice":
            payments.record_invoice(request.user, payment, day("sent_on"), item)
        elif action == "received":
            payments.record_receipt(request.user, payment, day("received_on"), request.data.get("amount"))
        elif action == "close":
            payments.close(request.user, payment)
        elif action == "refused":
            line = get_object_or_404(PaymentLine, pk=request.data.get("line_id"), payment=payment)
            payments.decide_refused(request.user, line, request.data.get("decision"))
        elif action == "event":
            payments.open_event(request.user, payment, f"Late payment: {payment.month:%B %Y}")
        else:
            return Response({"detail": "Unknown action."}, status=404)
        payment.refresh_from_db()
        return Response(payments.data(payment, full=True))
