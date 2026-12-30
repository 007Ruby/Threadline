"""Marking a document as sent. Threadline never sends: a person says it went, and when."""
from django.db import transaction
from rest_framework.exceptions import ValidationError

from audit.services import record_audit
from core import confirm
from records.models import Deadline
from tracking import guards
from tracking.models import SentRecord

# The contract date rule whose due date sending this kind of document completes.
COMPLETES = {"notice": "notice", "claim": "detailed_claim", "statement": "monthly_statement", "invoice": "tax_invoice"}


def _complete_due_date(event, kind, sent_on):
    rule = COMPLETES.get(kind)
    if event is None or rule is None:
        return None
    deadline = Deadline.objects.filter(event=event, contract_rule=rule, status=Deadline.Status.OPEN).order_by("due_date").first()
    if deadline is not None:
        deadline.status, deadline.status_reason = Deadline.Status.DONE, f"Sent on {sent_on:%d %B %Y}."
        deadline.save()
    return deadline


@transaction.atomic
def mark_sent(actor, project, *, kind, title, sent_on, event=None, recipient="", method=SentRecord.Method.EMAIL,
              received_on=None, publication=None, item=None, payment=None):
    if publication is not None and SentRecord.objects.filter(publication=publication).exists():
        raise ValidationError({"detail": "This is already marked as sent."})
    if item is not None and SentRecord.objects.filter(item=item).exists():
        raise ValidationError({"detail": "This email is already marked as a sent document."})
    if received_on and received_on < sent_on:
        raise ValidationError({"received_on": "It can't be received before it was sent."})
    if event is not None and event.is_payment:
        payment = event.payment
    confirm.ask(actor, event or payment or project, guards.dates(project, "it was sent", sent_on))
    sent = SentRecord.objects.create(
        project=project, event=event, payment=payment, kind=kind, title=title[:300], sent_on=sent_on, recipient=recipient[:200],
        method=method, received_on=received_on, publication=publication, item=item, marked_by=actor,
    )
    sent.completed_deadline = _complete_due_date(event, kind, sent_on)
    sent.save(update_fields=["completed_deadline", "updated_at"])
    record_audit(actor, "document.marked_sent", sent, kind=kind, sent_on=str(sent_on),
                 publication=str(publication.pk) if publication else None, item=str(item.pk) if item else None)
    from tracking.issues import on_sent  # The issue moves to its next step.

    on_sent(actor, sent)
    return sent


@transaction.atomic
def set_received(actor, sent, received_on):
    if received_on and received_on < sent.sent_on:
        raise ValidationError({"received_on": "It can't be received before it was sent."})
    before = sent.received_on
    sent.received_on = received_on
    sent.save(update_fields=["received_on", "updated_at"])
    record_audit(actor, "document.received_date", sent, received_on={"from": str(before), "to": str(received_on)})
    return sent


@transaction.atomic
def remind(actor, sent, on):
    """Bring this up on Today from a day someone picks, for everyone on the project. None clears it."""
    before, sent.chase_on = sent.chase_on, on
    sent.save(update_fields=["chase_on", "updated_at"])
    record_audit(actor, "document.remind", sent, on={"from": str(before) if before else None, "to": str(on) if on else None})
    return sent


@transaction.atomic
def unmark(actor, sent):
    """Undo marking as sent: the due date it completed opens again."""
    deadline = sent.completed_deadline
    if deadline is not None and deadline.status == Deadline.Status.DONE:
        deadline.status, deadline.status_reason = Deadline.Status.OPEN, ""
        deadline.save()
    record_audit(actor, "document.unmarked_sent", sent, kind=sent.kind, title=sent.title)
    from tracking.issues import on_unsent

    on_unsent(sent)
    if sent.kind == SentRecord.Kind.INVOICE and sent.payment_id:
        # Without its invoice, what's owed is the certified amount again.
        sent.payment.invoice_number, sent.payment.invoice_amount = "", None
        sent.payment.save(update_fields=["invoice_number", "invoice_amount", "updated_at"])
    sent.delete()
