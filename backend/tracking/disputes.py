"""A rejected claim, and "In dispute": a state the claim's event stays in until someone records how it ended.

Threadline doesn't follow what happens inside a dispute, because every contract sets that differently and it's work for
a lawyer. It keeps the records together, and shows one date: the last day to challenge the rejection, if this contract
sets one, because missing it can lose the right to dispute at all. Nothing here calls the AI.
"""
from datetime import date

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from audit.services import record_audit
from records.models import Deadline
from core import confirm
from tracking import guards, contract_dates, milestones
from tracking.models import DISPUTE_OUTCOMES, Issue

Status = Deadline.Status
RECORDS = {"rejected": "claim_rejected", "in_dispute": "in_dispute"}
RULE = "dispute_raise"  # The one date kept: how long this contract gives to challenge a rejection.
CHALLENGED = "You challenged the rejection."
REPLIED = "They replied to the claim."
NOT_TRACKED = "Threadline doesn't track dispute deadlines. Check these with your lawyer."


def dates(issue):
    """The day each thing happened, or None. These are the event's own milestones."""
    rows = issue.event.milestones.filter(kind__in=RECORDS.values(), undone_at__isnull=True).order_by("on_date", "created_at")
    found = {row.kind: row.on_date for row in rows}
    return {name: found.get(kind) for name, kind in RECORDS.items()}


def explain(issue, rule=RULE, usual_start="claim_rejected"):
    """How the last day to challenge is worked out, or None while the contract sets none."""
    return contract_dates.count(issue.project, rule, {"claim_rejected": dates(issue)["rejected"]}, usual_start)


def stage(issue):
    """"rejected", "in_dispute", or None while the claim hasn't been rejected."""
    if issue.settled or issue.kind != Issue.Kind.NOTICE or not (issue.detailed_claim_id or issue.final_claim_id):
        return None
    if issue.rejection_disputed:
        return "in_dispute"
    return "rejected" if dates(issue)["rejected"] else None


def sync(issue, actor=None):
    """Keep the last day to challenge while it still matters. Marking it in dispute answers it."""
    if issue.settled or issue.kind != Issue.Kind.NOTICE:
        return
    now = stage(issue)
    current = issue.deadlines.filter(contract_rule=RULE).first()
    if now == "in_dispute":
        if current and current.status == Status.OPEN:
            current.status, current.status_reason = Status.DONE, CHALLENGED
            current.save()
        return
    found = explain(issue) if now == "rejected" else None
    if found is None:
        if current and current.status == Status.OPEN and current.due_date_override is None:
            current.delete()  # What it counted from was undone.
        return
    counted = {"start_date": found["start"], "period_days": found["days"], "day_basis": found["basis"], "starts_from": found["counted_from"]}
    if current is None:
        current = Deadline.objects.create(event=issue.event, issue=issue, action="Challenge the rejection", contract_rule=RULE, confirmed_by=actor or issue.started_by, **counted)
        record_audit(actor, "deadline.added_by_issue", current, company=issue.project.company, rule=RULE)
        return
    if current.status == Status.DONE and current.status_reason == CHALLENGED:
        current.status, current.status_reason = Status.OPEN, ""
    for field, value in counted.items():
        setattr(current, field, value)
    current.save()


def _leave(issue):
    issue.rejection_disputed, issue.dispute_note = False, ""
    issue.save(update_fields=["rejection_disputed", "dispute_note", "updated_at"])


def follow(actor, event):
    """After a milestone is added, corrected or undone: the state and the due date follow."""
    for issue in event.issues.filter(kind=Issue.Kind.NOTICE, outcome="").select_related("event", "project"):
        reply, when = issue.deadlines.filter(contract_rule="engineer_reply"), dates(issue)
        if when["rejected"]:
            reply.filter(status=Status.OPEN).update(status=Status.DONE, status_reason=REPLIED)
        else:
            reply.filter(status=Status.DONE, status_reason=REPLIED).update(status=Status.OPEN, status_reason="")
        if issue.rejection_disputed and not (when["rejected"] and when["in_dispute"]):
            _leave(issue)  # With no rejection there's nothing to dispute.
        sync(issue, actor)


def _mark(actor, issue, name, on_date):
    existing = milestones.current(issue.event, RECORDS[name])
    if existing is None:
        milestones.add(actor, issue.event, RECORDS[name], on_date)
    elif existing.on_date != on_date:
        milestones.correct(actor, existing, on_date)
    issue.refresh_from_db()


def _claimed(issue):
    if issue.kind != Issue.Kind.NOTICE or not (issue.detailed_claim_id or issue.final_claim_id):
        raise ValidationError({"detail": "Send the claim first."})
    if issue.settled:
        raise ValidationError({"detail": "This claim is settled. Reopen it first."})


@transaction.atomic
def reject(actor, issue, on_date: date):
    """The Engineer rejected some or all of the claim. What to do about it is asked next."""
    _claimed(issue)
    claim = issue.final_claim or issue.detailed_claim
    confirm.ask(actor, issue, guards.dates(issue.project, "it was rejected", on_date, claim.sent_on, "your claim went out"))
    _mark(actor, issue, "rejected", on_date)
    record_audit(actor, "issue.rejected", issue, on_date=str(on_date))
    return issue


@transaction.atomic
def start(actor, issue, on_date=None, note="", rejected_on=None):
    """Mark it in dispute from on_date. Called again, it corrects the date and the note."""
    _claimed(issue)
    on_date = on_date or timezone.localdate()
    if rejected_on or dates(issue)["rejected"] is None:
        _mark(actor, issue, "rejected", rejected_on or on_date)
    if on_date < dates(issue)["rejected"]:
        raise ValidationError({"on_date": f"The claim was only rejected on {dates(issue)['rejected']:%d %B %Y}."})
    _mark(actor, issue, "in_dispute", on_date)
    issue.rejection_disputed, issue.dispute_note = True, str(note or "").strip()[:1000]
    issue.save(update_fields=["rejection_disputed", "dispute_note", "updated_at"])
    record_audit(actor, "issue.in_dispute", issue, on_date=str(on_date))
    sync(issue, actor)
    return issue


@transaction.atomic
def stop(actor, issue):
    """Marked by mistake. The claim goes back to being rejected, with its date to challenge."""
    marked = milestones.current(issue.event, RECORDS["in_dispute"])
    if marked is None or not issue.rejection_disputed:
        raise ValidationError({"detail": "This claim isn't in dispute."})
    milestones.undo(actor, marked)
    issue.refresh_from_db()
    record_audit(actor, "issue.dispute_stopped", issue)
    return issue


def ended(outcome):
    return outcome in DISPUTE_OUTCOMES


def words(issue):
    """One sentence for the chatbot and the AI. Empty while there's no rejection."""
    when, now = dates(issue), stage(issue)
    if now == "rejected":
        return f"The Engineer rejected its claim on {when['rejected']}."
    if now == "in_dispute":
        return f"Its rejected claim has been in dispute since {when['in_dispute']}." + (f" Note: {issue.dispute_note}" if issue.dispute_note else "")
    return ""
