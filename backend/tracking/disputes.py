"""A rejected claim, and the dispute that can follow it. It stays on the claim's event, with everything behind it.

What it goes through comes from this project's contract (tracking/dispute_route.py), and so does every date
(tracking/contract_dates.py). How far it has got is worked out from milestones on the trail, so correcting or undoing
one moves the dates with it. Nothing here calls the AI, and no dispute document is written here.
"""
from datetime import date

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from audit.services import record_audit
from records.models import Deadline
from tracking import contract_dates, dispute_route, milestones
from tracking.models import DisputeRoute, Issue

Step, Status = DisputeRoute.Step, Deadline.Status
# What a person records, the milestone it puts on the trail, and what a period can call that day.
RECORDS = {"rejected": "claim_rejected", "raised": "dispute_raised", "decided": "dispute_decided", "objected": "dispute_objected", "final": "dispute_final"}
# The due date each stage waits for: (rule, what's due, what it usually counts from).
DUE = {
    "rejected": ("dispute_raise", "Raise the dispute", "claim_rejected"), "raise": ("dispute_raise", "Raise the dispute", "claim_rejected"),
    "decision": ("dispute_decision", "Decision on the dispute", "dispute_raised"), "object": ("dispute_objection", "Object to the decision", "dispute_decided"),
}
MOVED_ON = "The dispute moved on."
REPLIED = "They replied to the claim."


def dates(issue):
    """The day each thing happened, or None. These are the event's own milestones."""
    # One lookup for all five, as Today asks this of every claim. The latest of each kind is last, so it wins.
    rows = issue.event.milestones.filter(kind__in=RECORDS.values(), undone_at__isnull=True).order_by("on_date", "created_at")
    found = {row.kind: row.on_date for row in rows}
    return {name: found.get(kind) for name, kind in RECORDS.items()}


def explain(issue, rule, usual_start):
    """How a due date in the dispute is worked out, or None while it has none."""
    return contract_dates.count(issue.project, rule, {RECORDS[name]: on for name, on in dates(issue).items()}, usual_start)


def talks_end(issue):
    found = explain(issue, "dispute_talks", "dispute_raised")
    return found["due"] if found else None


def stage(issue):
    """What it's at, or None while the claim hasn't been rejected."""
    when = dates(issue)
    if issue.settled or issue.kind != Issue.Kind.NOTICE or not (issue.detailed_claim_id or issue.final_claim_id):
        return None
    if not issue.rejection_disputed:
        return "rejected" if when["rejected"] else None
    if when["raised"] is None:
        return "raise"
    route = dispute_route.confirmed(issue.project)
    if when["final"]:
        return "result"
    if route is None:
        return "unknown"  # Someone has to say what this contract sets before the next step can be named.
    if Step.DECISION in route.steps and when["objected"] is None:
        return "decision" if when["decided"] is None else "object"
    ends = talks_end(issue)
    if Step.TALKS in route.steps and (ends is None or ends >= timezone.localdate()):
        return "talks"
    return "final" if Step.FINAL in route.steps else "result"


def sync(issue, actor=None):
    """Keep one open due date, for the stage it's at. A stage gone back to gets its date back."""
    if issue.settled or issue.kind != Issue.Kind.NOTICE:
        return
    rule, action, usual = DUE.get(stage(issue), ("", "", ""))
    found = explain(issue, rule, usual) if rule else None
    mine = issue.deadlines.filter(contract_rule__in={entry[0] for entry in DUE.values()})
    for deadline in mine.exclude(contract_rule=rule).filter(status=Status.OPEN):
        deadline.status, deadline.status_reason = Status.DONE, MOVED_ON
        deadline.save()
    current = mine.filter(contract_rule=rule).first()
    if found is None:
        if current and current.status == Status.OPEN and current.due_date_override is None:
            current.delete()  # What it counted from was undone.
        return
    counted = {"start_date": found["start"], "period_days": found["days"], "day_basis": found["basis"], "starts_from": found["counted_from"]}
    if current is None:
        current = Deadline.objects.create(event=issue.event, issue=issue, action=action, contract_rule=rule, confirmed_by=actor or issue.started_by, **counted)
        record_audit(actor, "deadline.added_by_issue", current, company=issue.project.company, rule=rule)
        return
    if current.status == Status.DONE and current.status_reason == MOVED_ON:
        current.status, current.status_reason = Status.OPEN, ""
    for field, value in counted.items():
        setattr(current, field, value)
    current.save()


def follow(actor, event):
    """After a milestone is added, corrected or undone: the due dates follow. With no rejection there's nothing to dispute."""
    for issue in event.issues.filter(kind=Issue.Kind.NOTICE, outcome="").select_related("event", "project"):
        reply = issue.deadlines.filter(contract_rule="engineer_reply")
        if dates(issue)["rejected"]:
            reply.filter(status=Status.OPEN).update(status=Status.DONE, status_reason=REPLIED)
        else:
            reply.filter(status=Status.DONE, status_reason=REPLIED).update(status=Status.OPEN, status_reason="")
            if issue.rejection_disputed:
                issue.rejection_disputed = False
                issue.save(update_fields=["rejection_disputed", "updated_at"])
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
    _mark(actor, issue, "rejected", on_date)
    record_audit(actor, "issue.rejected", issue, on_date=str(on_date))
    return issue


@transaction.atomic
def start(actor, issue, on_date=None):
    """The contractor doesn't accept the rejection. on_date is when the claim was rejected, when that isn't recorded yet."""
    _claimed(issue)
    if on_date or dates(issue)["rejected"] is None:
        _mark(actor, issue, "rejected", on_date or timezone.localdate())
    issue.rejection_disputed = True
    issue.save(update_fields=["rejection_disputed", "updated_at"])
    record_audit(actor, "issue.rejection_disputed", issue)
    sync(issue, actor)
    return issue


@transaction.atomic
def stop(actor, issue):
    """Not disputing it after all. Once it's been raised, it ends by being settled instead."""
    if dates(issue)["raised"]:
        raise ValidationError({"detail": "The dispute has been raised. Say how it ended instead."})
    issue.rejection_disputed = False
    issue.save(update_fields=["rejection_disputed", "updated_at"])
    record_audit(actor, "issue.dispute_stopped", issue)
    sync(issue, actor)
    return issue


@transaction.atomic
def record(actor, issue, name, on_date: date):
    """A step happened: raised, decided, objected or final. Recording it again corrects its date."""
    if name not in RECORDS or name == "rejected":
        raise ValidationError({"step": "Choose a step."})
    if not issue.rejection_disputed or issue.settled:
        raise ValidationError({"detail": "This claim isn't in dispute."})
    raised = dates(issue)["raised"]
    if name != "raised" and raised is None:
        raise ValidationError({"detail": "Record when the dispute was raised first."})
    if name != "raised" and on_date < raised:
        raise ValidationError({"on_date": f"The dispute was only raised on {raised:%d %B %Y}."})
    _mark(actor, issue, name, on_date)
    record_audit(actor, "issue.dispute_step", issue, step=name, on_date=str(on_date))
    return issue


def progress(issue):
    """The contract's steps in order and how far this has got, for the thread at the top of the event."""
    when, route, now = dates(issue), dispute_route.confirmed(issue.project), stage(issue)
    steps = route.steps if route else []
    due = issue.deadlines.filter(contract_rule="dispute_decision", status=Status.OPEN).exclude(due_date=None).first()
    ends = talks_end(issue) if Step.TALKS in steps else None
    # A dispute that starts with a decision is raised by referring it, not by a notice.
    found = [("raised", "Referred" if steps[:1] == [Step.DECISION] else "Dispute raised", bool(when["raised"]), when["raised"], None)]
    if Step.DECISION in steps:
        found.append(("decision", "Decision", bool(when["decided"] or when["objected"]), when["decided"], due.due_date if due else None))
    if Step.TALKS in steps:
        found.append(("talks", "Settlement talks", now in ("final", "result"), None, ends))
    if Step.FINAL in steps:
        found.append(("final", dispute_route.FINAL_WORDS[route.final].removeprefix("a ").capitalize(), bool(when["final"]), when["final"], None))
    return {"steps": [{"key": key, "label": label, "done": done, "on": on, "due": until} for key, label, done, on, until in found],
            "clause": dispute_route.clause(route)}


def words(issue):
    """How far it's got, in one sentence, for the chatbot. Empty while there's no dispute."""
    when = dates(issue)
    if stage(issue) in (None, "rejected"):
        return f"The Engineer rejected its claim on {when['rejected']}." if stage(issue) else ""
    said = [f"{label} on {when[name]}" for name, label in (("raised", "raised"), ("decided", "decided"), ("objected", "objected to"), ("final", "sent for a final decision")) if when[name]]
    return f"Its rejected claim is in dispute{': ' + ', '.join(said) if said else ', not raised yet'}."
