"""Issues on an event: where each one is, what's next, and the due dates it brings.

Dates come from confirmed contract dates only (tracking/contract_dates.py). A rule nobody has confirmed gives no due
date; the issue then shows the small confirm box instead. Nothing here calls the AI.
"""
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from audit.services import record_audit
from core import confirm
from records.models import Deadline, ItemEventLink
from records.visibility import link_shared
from tracking import guards, contract_dates, milestones
from tracking.models import Issue, SentRecord

# The steps of each kind of issue, in order, as the progress line shows them.
NOTICE_STEPS = [
    ("notice", "Notice"), ("want_claim", "Claim?"), ("detailed_claim", "Detailed claim"), ("interim", "Interim claims"),
    ("final_claim", "Final claim"), ("reply", "Reply"), ("settled", "Settled"),
]
QUESTION_STEPS = [("rfi", "RFI"), ("reply", "Answer"), ("settled", "Settled")]
WARNING_STEPS = [("write", "Notice"), ("countdown", "Notice period"), ("check", "Fixed?"), ("settled", "Fixed")]
WARNING_RULES = {"suspension": "suspension_notice", "termination": "termination_notice"}
# What the app says when the notice period ends and the problem wasn't fixed. It never says "you can terminate".
NOT_FIXED = {
    "suspension": "You may now be able to suspend work. Legal advice recommended.",
    "termination": "The notice period has ended. Legal advice recommended before the next step.",
}

# Each due date an issue brings: (step, rule, action, what it counts from).
NOTICE_DUE = [("notice", "notice", "Give notice", "aware"), ("detailed_claim", "detailed_claim", "Send the detailed claim", "aware")]


def countdown_end(issue):
    """When the notice period ends, from the confirmed contract date. None while unknown."""
    found = issue.deadlines.filter(contract_rule=WARNING_RULES.get(issue.kind, "")).exclude(due_date=None).first()
    return found.due_date if found else None


def stage(issue):
    if issue.settled:
        return "settled"
    if issue.kind in WARNING_RULES:
        if issue.warning_id is None:
            return "write"
        end = countdown_end(issue)
        if issue.not_fixed:
            return "ended"
        return "check" if end and end <= timezone.localdate() else "countdown"
    if issue.kind == Issue.Kind.QUESTION:
        return "rfi" if issue.rfi_id is None else "reply"
    if issue.notice_id is None:
        return "notice"
    if issue.wants_claim is None:
        return "want_claim"
    if issue.detailed_claim_id is None:
        return "detailed_claim"
    ended = effects_ended(issue)
    if ended is not None and ended <= issue.detailed_claim.sent_on:
        return "reply"  # The effects had ended by the detailed claim, which is then the final one.
    if ended is None:
        return "interim"
    return "final_claim" if issue.final_claim_id is None else "reply"


def effects_ended(issue):
    """The date the effects ended, from the event's milestone, or None while they continue."""
    found = milestones.current(issue.event, "effects_ended")
    return found.on_date if found else None


def steps(issue):
    if issue.kind in WARNING_RULES:
        return WARNING_STEPS
    return NOTICE_STEPS if issue.kind == Issue.Kind.NOTICE else QUESTION_STEPS


def earliest_record_date(event):
    """The date of the event's first shared record: the starting guess for when the contractor became aware."""
    link = (
        ItemEventLink.objects.filter(event=event, unlinked_at__isnull=True).filter(link_shared())
        .select_related("item").order_by("item__occurred_at").first()
    )
    return link.item.day if link else None


def first_aware(event):
    """When you became aware: the day someone gave, the day you were told to make a change, or the first record's date."""
    from tracking import variations

    variation = variations.of(event)
    return event.aware_on or (variation.instructed_on if variation else None) or earliest_record_date(event) or event.occurred_on


def _due(issue, rule, action, start_key, start_date, actor=None, repeat=False):
    """Add the issue's due date for a rule, once (or again, for a repeating one), if the rule is confirmed."""
    if start_date is None or (not repeat and issue.deadlines.filter(contract_rule=rule).exists()):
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
            if (step == "notice" and issue.notice_id) or (step == "detailed_claim" and issue.detailed_claim_id):
                continue  # Already sent, so nothing is due.
            _due(issue, rule, action, start, issue.aware_on, actor)
        if issue.detailed_claim_id:
            claim = issue.final_claim or issue.detailed_claim
            current = stage(issue)
            if current == "interim":
                # Each interim claim is due a period after the previous claim; one is open at a time.
                previous = issue.last_interim or issue.detailed_claim
                if not issue.deadlines.filter(contract_rule="interim_claims", status=Deadline.Status.OPEN).exists():
                    _due(issue, "interim_claims", "Send the next interim claim", "previous_claim", previous.sent_on, actor, repeat=True)
            if current == "final_claim":
                issue.deadlines.filter(contract_rule="interim_claims", status=Deadline.Status.OPEN).update(
                    status=Deadline.Status.NOT_APPLICABLE, status_reason="The effects ended, so the final claim is next.")
                _due(issue, "final_claim", "Send the final claim", "effects_ended", effects_ended(issue), actor)
            if current == "reply":
                _due(issue, "engineer_reply", "Engineer's reply to the claim", "claim_received", claim.received_on or claim.sent_on, actor)
        from tracking import disputes  # A dispute follows the claim, so it builds on this.

        disputes.sync(issue, actor)
    elif issue.kind in WARNING_RULES:
        if issue.warning_id:
            warning = issue.warning
            # The countdown runs from when they received it, if known.
            _due(issue, WARNING_RULES[issue.kind], "Notice period ends", "notice_sent", warning.received_on or warning.sent_on, actor)
    elif issue.rfi_id:
        rfi = issue.rfi
        _due(issue, "rfi_reply", "Reply to the RFI", "rfi_sent", rfi.received_on or rfi.sent_on, actor)


def ensure_for_rule(project, actor=None):
    """After a contract date is confirmed: add the due dates open issues were waiting for."""
    for issue in Issue.objects.filter(project=project, outcome="").select_related("event", "notice", "detailed_claim", "rfi"):
        ensure_due_dates(issue, actor)


@transaction.atomic
def start(actor, event, kind, new=False, aware_on=None):
    """Start an issue, or return the open one of that kind already on the event. new starts another regardless.

    aware_on is the starting guess for a notice, when something says it better than the event's first record.
    """
    existing = None if new else Issue.objects.filter(event=event, kind=kind, outcome="").first()
    if existing:
        return existing
    issue = Issue.objects.create(project=event.project, event=event, kind=kind, started_by=actor,
                                 aware_on=(aware_on or first_aware(event)) if kind == Issue.Kind.NOTICE else None)
    record_audit(actor, "issue.started", issue, company=event.project.company, kind=kind)
    if kind == Issue.Kind.NOTICE and aware_on is None and event.aware_on:
        return confirm_aware(actor, issue, issue.aware_on)  # Someone already gave this day, so it isn't asked again.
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
    if not wants_claim:
        confirm.ask(actor, issue, [guards.left_running(issue.event, "no-claim")])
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
    ensure_due_dates(issue, actor)
    record_audit(actor, "issue.reopened", issue, was=was)
    return issue


@transaction.atomic
def record_agreed(actor, issue, days, amount):
    """What the Engineer agreed: more time, money or both. Can be corrected later."""
    from tracking.payments import _amount

    if days not in (None, "") and (not str(days).isdigit() or int(days) > 3650):
        raise ValidationError({"agreed_days": "Enter a whole number of days."})
    issue.agreed_days = int(days) if days not in (None, "") else None
    issue.agreed_amount = _amount(amount, "agreed_amount") if amount not in (None, "") else None
    confirm.ask(actor, issue, [guards.already_agreed(issue, issue.agreed_amount)])
    issue.save(update_fields=["agreed_days", "agreed_amount", "updated_at"])
    record_audit(actor, "issue.agreed", issue, days=issue.agreed_days, amount=str(issue.agreed_amount))
    return issue


def agreed_words(issue, currency):
    """"12 days and AED 45,000", or empty when nothing was recorded."""
    parts = []
    if issue.agreed_days:
        parts.append("1 day" if issue.agreed_days == 1 else f"{issue.agreed_days} days")
    if issue.agreed_amount:
        parts.append(f"{currency} {issue.agreed_amount:,.2f}".removesuffix(".00"))
    return " and ".join(parts)


@transaction.atomic
def answer(actor, issue, answered_on, item=None):
    """The person confirms the RFI was answered, optionally pointing at the email that answered it."""
    if issue.kind != Issue.Kind.QUESTION:
        raise ValidationError({"detail": "Only a question has an answer."})
    confirm.ask(actor, issue, guards.dates(issue.project, "it was answered", answered_on, issue.rfi.sent_on if issue.rfi else None, "your question went out"))
    issue.answer_item, issue.answered_on = item, answered_on
    issue.save(update_fields=["answer_item", "answered_on", "updated_at"])
    return settle(actor, issue, Issue.Outcome.ANSWERED, answered_on)


def on_sent(actor, sent):
    """Marking a document sent moves its issue on, starting the issue when there isn't one yet."""
    if sent.event is None:
        return
    from tracking.variations import on_sent as variation_sent

    variation_sent(actor, sent)  # A new price starts the wait for an answer again.
    if sent.event.is_payment and sent.kind not in WARNING_RULES:
        return  # A payment follows its own steps. Only suspension and termination notices are tracked on one.
    if sent.kind == SentRecord.Kind.NOTICE:
        issue = start(actor, sent.event, Issue.Kind.NOTICE)
        if issue.notice_id is None:
            issue.notice = sent
    elif sent.kind == SentRecord.Kind.CLAIM:
        issue = start(actor, sent.event, Issue.Kind.NOTICE)
        if issue.detailed_claim_id is None:
            issue.detailed_claim, issue.wants_claim = sent, True
    elif sent.kind == SentRecord.Kind.INTERIM_CLAIM:
        issue = start(actor, sent.event, Issue.Kind.NOTICE)
        issue.last_interim = sent
        # This interim claim was the one due; the next one is counted from it.
        issue.deadlines.filter(contract_rule="interim_claims", status=Deadline.Status.OPEN).update(
            status=Deadline.Status.DONE, status_reason=f"Sent on {sent.sent_on:%d %B %Y}.")
    elif sent.kind == SentRecord.Kind.FINAL_CLAIM:
        issue = start(actor, sent.event, Issue.Kind.NOTICE)
        issue.final_claim = sent
        issue.deadlines.filter(contract_rule="final_claim", status=Deadline.Status.OPEN).update(
            status=Deadline.Status.DONE, status_reason=f"Sent on {sent.sent_on:%d %B %Y}.")
    elif sent.kind in (SentRecord.Kind.SUSPENSION, SentRecord.Kind.TERMINATION):
        issue = start(actor, sent.event, sent.kind)
        if issue.warning_id is None:
            issue.warning = sent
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
    if sent.completed_deadline_id is None:
        # Sending it can be what started the issue, and with it the due date it meets.
        from tracking.sending import complete_due_date

        sent.completed_deadline = complete_due_date(sent.event, sent.kind, sent.sent_on)
        sent.save(update_fields=["completed_deadline", "updated_at"])


def on_unsent(sent):
    """Undoing "mark as sent" steps its issue back."""
    for field in ("notice", "detailed_claim", "last_interim", "final_claim", "rfi", "warning"):
        Issue.objects.filter(**{field: sent}).update(**{field: None})


def all_settled(event):
    found = list(Issue.objects.filter(event=event).values_list("outcome", flat=True))
    return bool(found) and all(found)


NEXT = {
    "notice": "Send the notice. It protects your right to more time or money; you don't have to claim later.",
    "want_claim": "Do you want to claim?",
    "detailed_claim": "Write and send the detailed claim.",
    "interim": "The effects continue: send interim claims until they end, then record the date they ended.",
    "final_claim": "The effects have ended. Write and send the final claim.",
    "reply": "Waiting for the Engineer's reply.",
    "rfi": "Send the RFI.",
    "write": "Write the notice, send it yourself, then mark it sent with the date they received it.",
    "countdown": "The notice period is running. Was this fixed? A reply isn't a fix.",
    "check": "The notice period has ended. Has this been fixed?",
}
RULE_FOR_STEP = {"notice": "notice", "detailed_claim": "detailed_claim", "interim": "interim_claims", "final_claim": "final_claim"}


def rule_needed(issue):
    """The contract date the current step needs that nobody has confirmed, so the small box can ask."""
    current = stage(issue)
    if issue.kind in WARNING_RULES:
        rule = WARNING_RULES[issue.kind] if current == "countdown" else None
    else:
        rule = RULE_FOR_STEP.get(current) if issue.kind == Issue.Kind.NOTICE else ("rfi_reply" if current == "reply" else None)
    if rule and not contract_dates.is_confirmed(issue.project, rule):
        return rule
    return None


def data(issue):
    current = stage(issue)
    keys = [key for key, _ in steps(issue)]
    position = keys.index("check" if current == "ended" else current)
    person = issue.settled_by
    if current == "ended":
        next_step = NOT_FIXED[issue.kind]
    elif issue.kind == Issue.Kind.QUESTION and current == "reply":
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
        "effects_ended_on": effects_ended(issue) if issue.kind == Issue.Kind.NOTICE else None,
        "countdown_ends": countdown_end(issue) if issue.kind in WARNING_RULES else None,
        "outcome": issue.outcome or None, "outcome_label": issue.get_outcome_display() if issue.outcome else None,
        "settled_by": (person.display_name or person.username) if person else None, "settled_on": issue.settled_on,
        "rule_needed": rule_needed(issue),
        "due": [{"id": str(d.pk), "action": d.action, "due_date": d.due_date, "status": d.status} for d in issue.deadlines.order_by("due_date")],
    }


@transaction.atomic
def fixed(actor, issue):
    """The problem was put right (a reply alone isn't a fix): the notice is settled."""
    if issue.kind not in WARNING_RULES:
        raise ValidationError({"detail": "Only a notice of suspension or termination asks this."})
    return settle(actor, issue, Issue.Outcome.FIXED)


@transaction.atomic
def not_fixed(actor, issue):
    """The notice period ended without a fix. Recorded; what to do next is the person's decision."""
    if issue.kind not in WARNING_RULES:
        raise ValidationError({"detail": "Only a notice of suspension or termination asks this."})
    issue.not_fixed = True
    issue.save(update_fields=["not_fixed", "updated_at"])
    record_audit(actor, "issue.not_fixed", issue, kind=issue.kind)
    return issue
