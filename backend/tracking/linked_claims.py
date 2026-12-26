"""A claim that starts somewhere else: an event opened from a payment or a variation, and the way back.

Notices and claims are only ever on events. A payment or variation links to the event that claims what it couldn't
settle, and the event says where it came from, so either can be reached from the other.
"""
from records.models import ItemEventLink
from records.visibility import link_shared
from tracking import issues
from tracking.homes import home_of
from tracking.models import Issue, Payment, Variation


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
    """The payment or variation an event claims for, or None when it started on its own."""
    return Payment.objects.filter(event=event).select_related("file").first() or Variation.objects.filter(event=event).select_related("file").first()


def came_from(event):
    """Where an event came from, for the link at the top of its page."""
    source = source_of(event)
    if source is None:
        return None
    home = home_of(source.file)
    return {key: home[key] for key in ("kind", "title", "link")}


def aware_words(event, aware_on):
    """What the starting guess for "became aware" is based on, when it isn't the event's first record."""
    source = source_of(event)
    if isinstance(source, Payment) and source.certified_on == aware_on:
        return "That's the day the Engineer certified less than you asked for."
    if isinstance(source, Variation) and source.answered_on == aware_on:
        return "That's the day the Engineer agreed less than you asked for. If the change had already delayed you or cost you more, use the earlier date."
    if isinstance(source, Variation) and source.instructed_on == aware_on:
        return "That's the day you were told to make the change."
    return ""
