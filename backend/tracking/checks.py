"""Suggestions worked out by code alone, and the daily check. No AI is involved, so these work with the AI off."""
from datetime import timedelta

from django.utils import timezone

from records.models import AISuggestion, EmailDetail, Event, ItemEventLink
from records.visibility import link_shared
from tracking import suggestions
from tracking.models import SentRecord

T = AISuggestion.Type


def check_unsent(event):
    """A sent email on the event after an unsent published document: probably that document going out."""
    from tracking.trail import _published

    waiting = _published(event)
    if len(waiting) != 1:
        return
    publication = waiting[0]
    links = ItemEventLink.objects.filter(event=event, unlinked_at__isnull=True, item__email__direction=EmailDetail.Direction.SENT).filter(link_shared())
    for link in links.select_related("item").filter(item__occurred_at__gte=publication.created_at.replace(hour=0, minute=0)):
        if not SentRecord.objects.filter(item=link.item).exists():
            suggestions.propose(event, T.MARK_SENT, sources=[{"item_id": str(link.item_id), "quote": ""}],
                                ai_values={"sent_on": link.item.occurred_at.date().isoformat()},
                                payload={"kind": publication.draft.kind, "publication_id": str(publication.pk)},
                                reason=f"You sent this email after publishing “{publication.title}”.")
            return


def check_notice(event):
    """A sent email that says it's a notice, on an event with no notice recorded: ask whether it is the notice."""
    if SentRecord.objects.filter(event=event, kind=SentRecord.Kind.NOTICE).exists():
        return
    links = ItemEventLink.objects.filter(
        event=event, unlinked_at__isnull=True, item__email__direction=EmailDetail.Direction.SENT, item__title__iregex=r"\mnotice\M",
        item__responds_to__isnull=True, item__sent_record__isnull=True,
    ).filter(link_shared())
    link = links.select_related("item").order_by("item__occurred_at").first()
    if link is not None:
        day = link.item.occurred_at.date()
        suggestions.propose(event, T.MARK_SENT, sources=[{"item_id": str(link.item_id), "quote": ""}], ai_values={"sent_on": day.isoformat()},
                            payload={"kind": "notice"}, reason=f"You sent “{link.item.title}” on {day.day} {day:%B}.")


def check_event(event):
    """What code can notice on one event."""
    if event.status == Event.Status.OPEN:
        check_unsent(event)
        if not (event.is_payment or event.is_variation):  # Notices are only on events.
            check_notice(event)


def run_checks(project):
    for event in Event.files.filter(project=project, binned_at__isnull=True, status=Event.Status.OPEN):
        check_event(event)
    check_payments(project, timezone.localdate())


def check_payments(project, today):
    """Make the current months, and ask about emails that look like a payment step. Due dates are in What's next."""
    from records.models import Item
    from tracking import payments
    
    payments.ensure_months(project, today)
    # Payment emails in each person's own mailbox. Their cards are seen only by the email's owner.
    recent = Item.objects.filter(project=project, type=Item.Type.EMAIL, occurred_at__date__gte=today - timedelta(days=60), binned_at__isnull=True,
                                 sent_record__isnull=True).select_related("email")
    for item in recent:
        found = payments.matching(item, create=True)
        if found is None or found[1] is None:
            continue
        payment, step = found
        source, day = [{"item_id": str(item.pk), "quote": ""}], item.occurred_at.date().isoformat()
        if step == "statement" and payments.statement(payment) is None:
            suggestions.propose(None, T.STATEMENT_SENT, sources=source, payment=payment, ai_values={"sent_on": day},
                                reason=payments.why_matched(payment, item, step))
        elif step == "ipc" and payment.certified_on is None:
            suggestions.propose(None, T.IPC_RECEIVED, sources=source, payment=payment, ai_values={"certified_on": day},
                                reason=payments.why_matched(payment, item, step))
        elif step == "receipt" and payment.certified_on and payment.closed_on is None:
            suggestions.propose(None, T.PAYMENT_RECEIVED, sources=source, payment=payment, ai_values={"received_on": day},
                                reason=payments.why_matched(payment, item, step))
