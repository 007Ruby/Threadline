"""Suggestions worked out by code alone, and the daily check. No AI is involved, so these work with the AI off."""
import re
from datetime import timedelta

from django.utils import timezone

from records.models import AISuggestion, Deadline, EmailDetail, Event, ItemEventLink
from records.visibility import link_shared
from tracking import issues, suggestions
from tracking.models import Issue, SentRecord

T = AISuggestion.Type
CLAIM_WARNING_DAYS = 14


def _source(sent):
    return [{"item_id": str(sent.item_id), "quote": ""}] if sent and sent.item_id else []


def check_issue(issue, today):
    event = issue.event
    if issue.kind == Issue.Kind.NOTICE and issue.notice_id and issue.wants_claim is None:
        suggestions.propose(event, T.WANT_CLAIM, sources=_source(issue.notice), issue=issue, ai_values={"wants_claim": "yes"},
                            reason="The notice is marked as sent. Decide whether to go on to a detailed claim.")
    if issue.kind == Issue.Kind.NOTICE and issue.wants_claim is not False and issue.detailed_claim_id is None:
        due = issue.deadlines.filter(contract_rule="detailed_claim", status=Deadline.Status.OPEN, due_date__lte=today + timedelta(days=CLAIM_WARNING_DAYS)).first()
        if due:
            suggestions.propose(event, T.DETAILED_CLAIM_DUE, sources=_source(issue.notice), issue=issue, key=str(due.pk),
                                reason=f"The detailed claim is due on {due.due_date:%d %B %Y}.")
    due = issue.deadlines.filter(contract_rule="interim_claims", status=Deadline.Status.OPEN, due_date__lte=today + timedelta(days=CLAIM_WARNING_DAYS)).first()
    if due:
        suggestions.propose(event, T.INTERIM_CLAIM_DUE, sources=_source(issue.last_interim or issue.detailed_claim), issue=issue, key=str(due.pk),
                            reason=f"The next interim claim is due on {due.due_date:%d %B %Y}.")
    if issue.kind == Issue.Kind.NOTICE and issues.stage(issue) == "final_claim":
        # Suggested as soon as the effects end, whatever the period, so the final claim is never missed.
        due = issue.deadlines.filter(contract_rule="final_claim", status=Deadline.Status.OPEN).first()
        when = f" It's due on {due.due_date:%d %B %Y}." if due else ""
        suggestions.propose(event, T.FINAL_CLAIM_DUE, sources=_source(issue.last_interim or issue.detailed_claim), issue=issue,
                            reason=f"The effects have ended, so the final claim is next.{when}")
    late = issue.deadlines.filter(contract_rule__in=["engineer_reply", "rfi_reply"], status=Deadline.Status.OPEN, due_date__lt=today).first()
    if late:
        sent = issue.detailed_claim or issue.rfi
        suggestions.propose(event, T.LATE_REPLY, sources=_source(sent), issue=issue, key=str(late.pk),
                            reason=f"The reply was due on {late.due_date:%d %B %Y} and nothing is recorded as answering it.")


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


def close_stale(project):
    """A card about a due date goes once that date is done or no longer applies: it was about that date only."""
    stale = AISuggestion.objects.filter(project=project, status=AISuggestion.Status.PENDING, payload__has_key="key",
                                        type__in=[T.DETAILED_CLAIM_DUE, T.INTERIM_CLAIM_DUE, T.LATE_REPLY])
    for card in stale:
        if not Deadline.objects.filter(pk=card.payload["key"], status=Deadline.Status.OPEN).exists():
            card.status, card.dismiss_reason, card.decided_at = AISuggestion.Status.REJECTED, "resolved", timezone.now()
            card.save(update_fields=["status", "dismiss_reason", "decided_at"])


def run_checks(project):
    today = timezone.localdate()
    close_stale(project)
    for issue in Issue.objects.filter(project=project, outcome="", event__binned_at__isnull=True).select_related("event", "notice", "detailed_claim", "rfi"):
        check_issue(issue, today)
    for event in Event.objects.filter(project=project, binned_at__isnull=True, status=Event.Status.OPEN):
        check_unsent(event)
    check_payments(project, today)


# Words that mark a payment email. Code reads these; the AI isn't asked.
STATEMENT_WORDS = ("statement", "interim payment application", "payment application", "ipa")
IPC_WORDS = ("interim payment certificate", "payment certificate", "ipc")
RECEIPT_WORDS = ("remittance", "payment advice", "payment made", "transfer confirmation")


def _mentions(item, words):
    text = f"{item.title} {' '.join(item.references)}".lower()
    return any(re.search(rf"\b{re.escape(word)}\b", text) for word in words)


def check_payments(project, today):
    from records.models import Item
    from tracking import payments
    from tracking.models import Payment, PaymentLine

    payments.ensure_months(project, today)
    for payment in Payment.objects.filter(project=project, closed_on__isnull=True).order_by("month"):
        current, due = payments.stage(payment), payments.due_dates(payment)
        statement_src = payments.statement(payment)
        source = _source(statement_src)
        if current == "statement_due" and due["statement"] and due["statement"] <= today + timedelta(days=CLAIM_WARNING_DAYS):
            suggestions.propose(None, T.STATEMENT_DUE, sources=[], payment=payment, reason=f"The statement for {payment.month:%B %Y} is due on {due['statement']:%d %B %Y}.")
        if current == "waiting_ipc" and due["ipc"] and due["ipc"] < today:
            suggestions.propose(None, T.IPC_LATE, sources=source, payment=payment, reason=f"The IPC was due on {due['ipc']:%d %B %Y}.")
        if current == "tax_invoice":
            suggestions.propose(None, T.INVOICE_NEEDED, sources=source, payment=payment, ai_values={"sent_on": today.isoformat()},
                                reason="The IPC is certified, but no tax invoice is recorded. Payment may wait for it.")
        if payments.overdue_amount(payment, today) > 0:
            suggestions.propose(None, T.PAYMENT_LATE, sources=_source(payments.invoice(payment)) or source, payment=payment,
                                reason=f"{payments.overdue_amount(payment, today)} was due on {due['payment']:%d %B %Y} and hasn't all arrived.")
        if payment.lines.filter(kind=PaymentLine.Kind.REFUSED, decision="open").exists():
            suggestions.propose(None, T.REFUSED_WORK, sources=source, payment=payment,
                                reason="The Engineer refused some work. Accept it, ask again later, or open an event.")
    # Payment emails in each person's own mailbox. Their cards are seen only by the email's owner.
    recent = Item.objects.filter(project=project, type=Item.Type.EMAIL, occurred_at__date__gte=today - timedelta(days=60), binned_at__isnull=True,
                                 sent_record__isnull=True).select_related("email")
    for item in recent:
        direction = item.email.direction
        if direction == "sent" and _mentions(item, STATEMENT_WORDS):
            payment = payments.for_month(project, item.occurred_at.date())
            if payments.statement(payment) is None:
                suggestions.propose(None, T.STATEMENT_SENT, sources=[{"item_id": str(item.pk), "quote": ""}], payment=payment,
                                    ai_values={"sent_on": item.occurred_at.date().isoformat()}, reason=f"This looks like the statement for {payment.month:%B %Y}.")
        elif direction == "received" and _mentions(item, IPC_WORDS):
            payment = Payment.objects.filter(project=project, certified_on__isnull=True, sent_records__kind="statement").order_by("month").first()
            if payment:
                suggestions.propose(None, T.IPC_RECEIVED, sources=[{"item_id": str(item.pk), "quote": ""}], payment=payment,
                                    ai_values={"certified_on": item.occurred_at.date().isoformat()}, reason=f"This looks like the IPC for {payment.month:%B %Y}.")
        elif direction == "received" and _mentions(item, RECEIPT_WORDS):
            payment = Payment.objects.filter(project=project, certified_on__isnull=False, closed_on__isnull=True).order_by("month").first()
            if payment:
                suggestions.propose(None, T.PAYMENT_RECEIVED, sources=[{"item_id": str(item.pk), "quote": ""}], payment=payment,
                                    ai_values={"received_on": item.occurred_at.date().isoformat()}, reason=f"This looks like a payment for {payment.month:%B %Y}.")
