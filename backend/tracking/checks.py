"""Suggestions worked out by code alone, and the daily check. No AI is involved, so these work with the AI off."""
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
            suggestions.propose(event, T.DETAILED_CLAIM_DUE, sources=_source(issue.notice), issue=issue,
                                reason=f"The detailed claim is due on {due.due_date:%d %B %Y}.")
    due = issue.deadlines.filter(contract_rule="interim_claims", status=Deadline.Status.OPEN, due_date__lte=today + timedelta(days=CLAIM_WARNING_DAYS)).first()
    if due:
        suggestions.propose(event, T.INTERIM_CLAIM_DUE, sources=_source(issue.last_interim or issue.detailed_claim), issue=issue,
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
        suggestions.propose(event, T.LATE_REPLY, sources=_source(sent), issue=issue,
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


def run_checks(project):
    today = timezone.localdate()
    for issue in Issue.objects.filter(project=project, outcome="", event__binned_at__isnull=True).select_related("event", "notice", "detailed_claim", "rfi"):
        check_issue(issue, today)
    for event in Event.objects.filter(project=project, binned_at__isnull=True, status=Event.Status.OPEN):
        check_unsent(event)
