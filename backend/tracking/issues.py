"""Issues on an event: where each one is, what's next, and the due dates it brings.

Dates come from confirmed contract dates only (tracking/contract_dates.py). A rule nobody has confirmed gives no due
date; the issue then shows the small confirm box instead. Nothing here calls the AI.
"""
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from audit.services import record_audit
from records.models import Deadline, ItemEventLink
from records.visibility import link_shared
from tracking import contract_dates, milestones
from tracking.models import Issue, SentRecord

# The steps of each kind of issue, in order, as the progress line shows them.
NOTICE_STEPS = [("notice", "Notice"), ("want_claim", "Claim?"), ("detailed_claim", "Detailed claim"), ("reply", "Reply"), ("settled", "Settled")]
QUESTION_STEPS = [("rfi", "RFI"), ("reply", "Answer"), ("settled", "Settled")]

# Each due date an issue brings: (step, rule, action, what it counts from).
NOTICE_DUE = [("notice", "notice", "Give notice", "aware"), ("detailed_claim", "detailed_claim", "Send the detailed claim", "aware")]


def stage(issue):
    if issue.settled:
        return "settled"
    if issue.kind == Issue.Kind.QUESTION:
        return "rfi" if issue.rfi_id is None else "reply"
    if issue.notice_id is None:
        return "notice"
    if issue.wants_claim is None:
        return "want_claim"
    if issue.detailed_claim_id is None:
        return "detailed_claim"
    return "reply"


def steps(issue):
    return NOTICE_STEPS if issue.kind == Issue.Kind.NOTICE else QUESTION_STEPS


def earliest_record_date(event):
    """The date of the event's first shared record: the starting guess for when the contractor became aware."""
    link = (
        ItemEventLink.objects.filter(event=event, unlinked_at__isnull=True).filter(link_shared())
        .select_related("item").order_by("item__occurred_at").first()
    )
    return link.item.occurred_at.date() if link else None


def _due(issue, rule, action, start_key, start_date, actor=None):
    """Add the issue's due date for a rule, once, if the rule is confirmed and the start is known."""
    if start_date is None or issue.deadlines.filter(contract_rule=rule).exists():
        return None
    period = contract_dates.for_due_date(issue.project, rule)
    if period is None:
        return None  # Not confirmed: the small box asks first.
    days, basis = period
    deadline = Deadline.objects.create(
        event=issue.event, issue=issue, action=action, start_date=start_date, period_days=days, day_basis=basis,
        contract_rule=rule, starts_from=start_key, confirmed_by=actor or issue.started_by,
    )
    record_audit(actor, "deadline.added_by_issue", deadline, company=issue.project.company, rule=rule)
    return deadline


def ensure_due_dates(issue, actor=None):
    """Add any due date the issue is now ready for. Safe to call again: each is added once."""
    if issue.settled:
        return
    if issue.kind == Issue.Kind.NOTICE:
        for step, rule, action, start in NOTICE_DUE:
            if step == "detailed_claim" and issue.wants_claim is False:
                continue
            _due(issue, rule, action, start, issue.aware_on, actor)
        if issue.detailed_claim_id:
            claim = issue.detailed_claim
            _due(issue, "engineer_reply", "Engineer's reply to the claim", "claim_received", claim.received_on or claim.sent_on, actor)
    elif issue.rfi_id:
        rfi = issue.rfi
        _due(issue, "rfi_reply", "Reply to the RFI", "rfi_sent", rfi.received_on or rfi.sent_on, actor)


def ensure_for_rule(project, actor=None):
    """After a contract date is confirmed: add the due dates open issues were waiting for."""
    for issue in Issue.objects.filter(project=project, outcome="").select_related("event", "notice", "detailed_claim", "rfi"):
        ensure_due_dates(issue, actor)


@transaction.atomic
def start(actor, event, kind, new=False):
    """Start an issue, or return the open one of that kind already on the event. new starts another regardless."""
    existing = None if new else Issue.objects.filter(event=event, kind=kind, outcome="").first()
    if existing:
        return existing
    issue = Issue.objects.create(project=event.project, event=event, kind=kind, started_by=actor,
                                 aware_on=earliest_record_date(event) if kind == Issue.Kind.NOTICE else None)
    record_audit(actor, "issue.started", issue, company=event.project.company, kind=kind)
    ensure_due_dates(issue, actor)
    return issue


@transaction.atomic
def confirm_aware(actor, issue, on_date):
    """The person confirms or changes when they became aware. The milestone moves the due dates counted from it."""
    issue.aware_on, issue.aware_confirmed = on_date, True
    issue.save(update_fields=["aware_on", "aware_confirmed", "updated_at"])
    existing = milestones.current(issue.event, "became_aware")
    if existing is None:
        milestones.add(actor, issue.event, "became_aware", on_date)
    elif existing.on_date != on_date:
        milestones.correct(actor, existing, on_date)
    # Dates added before the milestone existed follow it too.
    for deadline in issue.deadlines.filter(starts_from="aware", status=Deadline.Status.OPEN, due_date_override__isnull=True).exclude(start_date=on_date):
        deadline.start_date = on_date
        deadline.save()
    record_audit(actor, "issue.aware_confirmed", issue, on_date=str(on_date))
    ensure_due_dates(issue, actor)
    return issue


@transaction.atomic
def decide_claim(actor, issue, wants_claim):
    """"Do you want to claim?" No settles it as "No claim needed"; it can be reopened."""
    if issue.kind != Issue.Kind.NOTICE:
        raise ValidationError({"detail": "Only a notice issue asks about claiming."})
    issue.wants_claim = wants_claim
    issue.save(update_fields=["wants_claim", "updated_at"])
    record_audit(actor, "issue.claim_decided", issue, wants_claim=wants_claim)
    if wants_claim:
        ensure_due_dates(issue, actor)
    else:
        settle(actor, issue, Issue.Outcome.NO_CLAIM_NEEDED)
    return issue


@transaction.atomic
def settle(actor, issue, outcome, on_date=None):
    if outcome not in Issue.Outcome.values:
        raise ValidationError({"outcome": "Choose how it ended."})
    issue.outcome, issue.settled_by, issue.settled_on = outcome, actor, on_date or timezone.localdate()
    issue.save(update_fields=["outcome", "settled_by", "settled_on", "updated_at"])
    # Its open due dates no longer apply; the history keeps why.
    issue.deadlines.filter(status=Deadline.Status.OPEN).update(status=Deadline.Status.NOT_APPLICABLE, status_reason=f"Issue settled: {issue.get_outcome_display()}.")
    milestone = {"no_claim_needed": "no_claim_needed", "claim_agreed": "claim_agreed", "answered": "rfi_answered"}.get(outcome, "settled")
    milestones.add(actor, issue.event, milestone, issue.settled_on)
    record_audit(actor, "issue.settled", issue, outcome=outcome)
    return issue


@transaction.atomic
def reopen(actor, issue):
    was = issue.outcome
    issue.outcome, issue.settled_by, issue.settled_on = "", None, None
    if was == Issue.Outcome.NO_CLAIM_NEEDED:
        issue.wants_claim = None  # Ask again.
    issue.save(update_fields=["outcome", "settled_by", "settled_on", "wants_claim", "updated_at"])
    issue.deadlines.filter(status=Deadline.Status.NOT_APPLICABLE, status_reason__startswith="Issue settled").update(status=Deadline.Status.OPEN, status_reason="")
    milestones.add(actor, issue.event, "reopened", timezone.localdate())
    record_audit(actor, "issue.reopened", issue, was=was)
    return issue


@transaction.atomic
def dispute_rejection(actor, issue, on_date):
    """The Engineer rejected the claim and the contractor disputes it: recorded, and the issue stays open."""
    issue.rejection_disputed = True
    issue.save(update_fields=["rejection_disputed", "updated_at"])
    milestones.add(actor, issue.event, "claim_rejected", on_date)
    record_audit(actor, "issue.rejection_disputed", issue)
    return issue


@transaction.atomic
def answer(actor, issue, answered_on, item=None):
    """The person confirms the RFI was answered, optionally pointing at the email that answered it."""
    if issue.kind != Issue.Kind.QUESTION:
        raise ValidationError({"detail": "Only a question has an answer."})
    issue.answer_item, issue.answered_on = item, answered_on
    issue.save(update_fields=["answer_item", "answered_on", "updated_at"])
    return settle(actor, issue, Issue.Outcome.ANSWERED, answered_on)


def on_sent(actor, sent):
    """Marking a document sent moves its issue on, starting the issue when there isn't one yet."""
    if sent.event is None:
        return
    if sent.kind == SentRecord.Kind.NOTICE:
        issue = start(actor, sent.event, Issue.Kind.NOTICE)
        if issue.notice_id is None:
            issue.notice = sent
    elif sent.kind == SentRecord.Kind.CLAIM:
        issue = start(actor, sent.event, Issue.Kind.NOTICE)
        if issue.detailed_claim_id is None:
            issue.detailed_claim, issue.wants_claim = sent, True
    elif sent.kind == SentRecord.Kind.RFI:
        # Each RFI is its own question.
        issue = Issue.objects.filter(event=sent.event, kind=Issue.Kind.QUESTION, outcome="", rfi__isnull=True).first() \
            or start(actor, sent.event, Issue.Kind.QUESTION, new=True)
        if issue.rfi_id is None:
            issue.rfi = sent
    else:
        return
    issue.save()
    ensure_due_dates(issue, actor)


def on_unsent(sent):
    """Undoing "mark as sent" steps its issue back."""
    for field in ("notice", "detailed_claim", "rfi"):
        Issue.objects.filter(**{field: sent}).update(**{field: None})


def all_settled(event):
    found = list(Issue.objects.filter(event=event).values_list("outcome", flat=True))
    return bool(found) and all(found)


NEXT = {
    "notice": "Send the notice. It protects your right to more time or money; you don't have to claim later.",
    "want_claim": "Do you want to claim?",
    "detailed_claim": "Write and send the detailed claim.",
    "reply": "Waiting for the Engineer's reply.",
    "rfi": "Send the RFI.",
}
RULE_FOR_STEP = {"notice": "notice", "detailed_claim": "detailed_claim"}


def rule_needed(issue):
    """The contract date the current step needs that nobody has confirmed, so the small box can ask."""
    current = stage(issue)
    rule = RULE_FOR_STEP.get(current) if issue.kind == Issue.Kind.NOTICE else ("rfi_reply" if current == "reply" else None)
    if rule and contract_dates.for_due_date(issue.project, rule) is None:
        return rule
    return None


def data(issue):
    current = stage(issue)
    keys = [key for key, _ in steps(issue)]
    position = keys.index(current)
    person = issue.settled_by
    if issue.kind == Issue.Kind.QUESTION and current == "reply":
        next_step = "Waiting for the answer. Confirm it here once it's answered."
    elif current == "settled":
        next_step = f"Settled: {issue.get_outcome_display()}."
    else:
        next_step = NEXT[current]
    return {
        "id": str(issue.pk), "kind": issue.kind, "kind_label": issue.get_kind_display(), "stage": current,
        "steps": [{"key": key, "label": label, "done": index < position, "current": index == position}
                  for index, (key, label) in enumerate(steps(issue))],
        "next_step": next_step, "aware_on": issue.aware_on, "aware_confirmed": issue.aware_confirmed,
        "wants_claim": issue.wants_claim, "rejection_disputed": issue.rejection_disputed,
        "outcome": issue.outcome or None, "outcome_label": issue.get_outcome_display() if issue.outcome else None,
        "settled_by": (person.display_name or person.username) if person else None, "settled_on": issue.settled_on,
        "rule_needed": rule_needed(issue),
        "due": [{"id": str(d.pk), "action": d.action, "due_date": d.due_date, "status": d.status} for d in issue.deadlines.order_by("due_date")],
    }
