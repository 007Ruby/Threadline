"""Suggestions worked out by code alone, and the daily check. No AI is involved, so these work with the AI off."""
import re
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


PRICED = re.compile(r"\b(?:proposal|quotation|quote|price|pricing|cost)\b", re.I)
ANSWERED = re.compile(r"\b(?:agree\w*|accept\w*|approve\w*|reject\w*|assess\w*|disagree\w*|cancel\w*|not\s+(?:\w+\s+){0,4}(?:variation|proceed\w*|ahead))\b", re.I)


def check_variation(variation):
    """A sent email that looks like the price, or a received one that looks like the Engineer's answer to it."""
    from tracking import variations
    from tracking.suggest_checks import answer_fits, price_fits

    event = variation.event
    sent = variations.price(variation)
    links = ItemEventLink.objects.filter(event=event, unlinked_at__isnull=True, item__sent_record__isnull=True).filter(link_shared())
    emails = links.exclude(item__email=None).select_related("item", "item__email").order_by("item__occurred_at")
    for item in [link.item for link in emails]:
        on, source = item.occurred_at.date(), [{"item_id": str(item.pk), "quote": ""}]
        if item.email.direction == EmailDetail.Direction.SENT:
            if price_fits(event, item) and PRICED.search(item.title):
                suggestions.propose(event, T.VARIATION_PRICED, sources=source, reason="You sent this, and its subject mentions a price or a proposal.")
        elif sent is not None and answer_fits(event, item) and on >= sent.sent_on and not variation.answer and ANSWERED.search(f"{item.title}\n{item.body}"):
            suggestions.propose(event, T.VARIATION_ANSWERED, sources=source, reason="It arrived after your price went out, and says something about agreeing it.")


REJECTS = re.compile(r"\b(?:reject\w*|not\s+(?:accept\w*|agree\w*|entitled)|no\s+entitlement|disallow\w*|disapprove\w*|cannot\s+(?:accept|agree))\b", re.I)
ABOUT_CLAIM = re.compile(r"\b(?:claim\w*|extension\s+of\s+time|EOT|entitle\w*|additional\s+(?:cost|payment|time))\b", re.I)


def check_rejection(event):
    """A received email, after the claim went out, with a sentence that turns the claim down. It's asked, never assumed."""
    from records.attachments import item_text
    from tracking import disputes, issues
    from tracking.reading import _sentences

    for issue in event.issues.filter(kind="notice", outcome="").select_related("event", "project", "detailed_claim", "final_claim"):
        claim = issue.final_claim or issue.detailed_claim
        if claim is None or disputes.dates(issue)["rejected"] or issues.stage(issue) not in ("reply", "interim", "final_claim"):
            continue
        links = ItemEventLink.objects.filter(event=event, unlinked_at__isnull=True, item__email__direction=EmailDetail.Direction.RECEIVED, item__occurred_at__date__gte=claim.sent_on)
        for link in links.filter(link_shared()).select_related("item", "item__email").order_by("item__occurred_at"):
            quote = next((s for s in _sentences(item_text(link.item)) if REJECTS.search(s) and ABOUT_CLAIM.search(s)), "")
            if quote:
                suggestions.propose(event, T.CLAIM_REJECTED, issue=issue, sources=[{"item_id": str(link.item_id), "quote": quote[:300]}],
                                    ai_values={"rejected_on": link.item.occurred_at.date().isoformat()}, reason="It arrived after your claim went out, and says it's turned down.")
                return


def check_event(event):
    """What code can notice on one event."""
    from tracking import variations

    if event.status == Event.Status.OPEN:
        check_unsent(event)
        variation = variations.of(event)
        if variation is not None:
            check_variation(variation)
        if not event.is_payment:  # Notices are only on events.
            check_notice(event)
            check_rejection(event)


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
