"""Move an event that is really a monthly payment or a variation to its own page, with its emails.

It can happen when an event was made before those pages existed, or an email was given an event of its own. A person
always decides: some events are about a payment but are claims in their own right, and those stay.
"""
import re

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from audit.services import record_audit
from records import services as record_services
from records.models import Deadline, ItemEventLink
from records.references import find_references
from tracking.models import Issue, Payment, PaymentLine, Variation
from tracking.payments import number
from tracking.reading import number_in

ABOUT_PAYMENT = re.compile(r"\b(?:IPC|(?:interim )?payment certificate|(?:interim|monthly) statement|payment application)\b", re.I)
DISPUTE = "Refused work: "  # How a claim opened from a payment starts. See payments.decide_refused.


ABOUT_VARIATION = re.compile(r"\b(?:variations?|change orders?|engineer'?s instruction|site instruction|(?:EI|SI|VO|VOR)\s*-?\s*\d+)\b", re.I)


def looks_like_variation(event):
    return not event.stays_event and bool(ABOUT_VARIATION.search(event.title)) and not Variation.objects.filter(event=event).exists() and not looks_like_payment(event)


def looks_like_payment(event):
    return not event.stays_event and not event.title.startswith(DISPUTE) and bool(ABOUT_PAYMENT.search(event.title))


def likely_payment(event):
    """Where it probably belongs: the payment already linked to it, the one with its number, or none."""
    found = list(Payment.objects.filter(project=event.project).order_by("-month"))
    wanted = number_in(event.title)
    return next((p for p in found if p.event_id == event.pk), None) or next((p for p in found if wanted and number(p) == wanted), None)


def blocker(event):
    """Why it can't be moved, or an empty string. Work that follows an event's own steps stays with the event."""
    if Issue.objects.filter(event=event).exists() or event.sent_records.exists() or event.drafts.exists():
        return "This event has a notice, claim or RFI on it, so it stays an event. You can still file its payment emails under the payment."
    return ""


@transaction.atomic
def move_to_payment(actor, event, payment):
    """Its records join the payment, each as private or shared as it was, and the empty event goes to the Bin."""
    if payment.project_id != event.project_id or event.is_payment:
        raise ValidationError({"payment_id": "Choose one of this project's payments."})
    reason = blocker(event)
    if reason:
        raise ValidationError({"detail": reason})
    moved = 0
    for link in ItemEventLink.objects.filter(event=event, unlinked_at__isnull=True).select_related("item"):
        _, added = ItemEventLink.objects.get_or_create(item=link.item, event=payment.file, unlinked_at=None, defaults={"linked_by": actor})
        link.unlinked_at = timezone.now()
        link.save()
        moved += added
    event.deadlines.filter(status=Deadline.Status.OPEN).update(status=Deadline.Status.NOT_APPLICABLE, status_reason="Moved to Payments, which counts its own dates.")
    if payment.event_id == event.pk:
        # It was the payment's dispute as well, so the refused work goes back to being undecided.
        payment.event = None
        payment.save(update_fields=["event", "updated_at"])
        payment.lines.filter(decision=PaymentLine.Decision.EVENT).update(decision=PaymentLine.Decision.OPEN)
    record_services.bin_event(actor, event)
    record_audit(actor, "event.moved_to_payment", event, payment=str(payment.pk), records=moved)
    return payment


def _join(actor, event, file):
    """The event's records are filed under the file too, each as private or shared as it was."""
    for link in ItemEventLink.objects.filter(event=event, unlinked_at__isnull=True).select_related("item"):
        ItemEventLink.objects.get_or_create(item=link.item, event=file, unlinked_at=None, defaults={"linked_by": actor})


@transaction.atomic
def track_as_variation(actor, event):
    """Follow the change on its own page. An event with a notice, claim or RFI stays, linked to it. An empty one goes to the Bin."""
    from tracking import variations

    if event.is_payment or event.is_variation or Variation.objects.filter(event=event).exists():
        raise ValidationError({"detail": "This is already tracked."})
    first = event.item_links.filter(unlinked_at__isnull=True, item__private=False).select_related("item").order_by("item__occurred_at").first()
    named = [ref for ref in find_references(event.title) if ref.startswith(("EI-", "SI-", "VO-", "VOR-"))]
    variation = variations.add(actor, event.project, event.title, reference=named[0] if named else "", description=event.description,
                               instructed_on=event.occurred_on or (first.item.occurred_at.date() if first else None))
    _join(actor, event, variation.file)
    if blocker(event):
        variation.event = event
        variation.save()
    else:
        ItemEventLink.objects.filter(event=event, unlinked_at__isnull=True).update(unlinked_at=timezone.now())
        event.deadlines.filter(status=Deadline.Status.OPEN).update(event=variation.file)  # Dates someone added still matter.
        record_services.bin_event(actor, event)
    record_audit(actor, "event.tracked_as_variation", event, variation=str(variation.pk), linked=variation.event_id is not None)
    return variation


def keep_as_event(actor, event):
    """"No, it's an event": never asked again."""
    event.stays_event = True
    event.save(update_fields=["stays_event", "updated_at"])
    record_audit(actor, "event.kept_as_event", event)
