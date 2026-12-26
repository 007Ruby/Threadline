"""A claim that starts somewhere else: an event opened from a payment, and the way back to it.

Notices and claims are only ever on events. A payment links to the event that claims what it couldn't settle, and the
event says where it came from, so either can be reached from the other.
"""
from records.models import ItemEventLink
from records.visibility import link_shared
from tracking import issues
from tracking.models import Issue, Payment


def open_claim(actor, project, file, *, title, aware_on, description=""):
    """An event holding the file's shared records, with its notice as the next step. Nothing is written or sent."""
    from records.services import create_event

    event = create_event(actor, project, title=title, description=description)
    # The shared records are the evidence for the claim, so the event starts with them.
    for link in ItemEventLink.objects.filter(event=file, unlinked_at__isnull=True).filter(link_shared()):
        ItemEventLink.objects.create(item=link.item, event=event, linked_by=actor)
    issues.start(actor, event, Issue.Kind.NOTICE, aware_on=aware_on)
    return event


def source_of(event):
    """The payment an event claims for, or None when it started on its own."""
    return Payment.objects.filter(event=event).select_related("file").first()


def came_from(event):
    """Where an event came from, for the link at the top of its page."""
    payment = source_of(event)
    if payment is None:
        return None
    return {"kind": "payment", "title": payment.title, "link": f"/payments?payment={payment.pk}"}


def aware_words(event, aware_on):
    """What the starting guess for "became aware" is based on, when it isn't the event's first record."""
    payment = source_of(event)
    if payment is not None and payment.certified_on == aware_on:
        return "That's the day the Engineer certified less than you asked for."
    return ""
