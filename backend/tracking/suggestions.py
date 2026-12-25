"""Suggestion cards: fixed types, each with a reason, sources, a main action, limited edits, and dismiss reasons.

The AI or code proposes; a person decides. Accepting does exactly what the card says, with the values the person
chose. Nothing is sent. Edits use only dates, choices and record picks, so no typed text ever goes back to the AI.
"""
from dataclasses import dataclass
from datetime import date, timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from audit.services import record_audit
from records.models import AISuggestion, Event, Item
from records.visibility import shared_items
from tracking import issues, milestones, sending
from tracking.models import Issue, SentRecord

T = AISuggestion.Type


@dataclass(frozen=True)
class Kind:
    title: str
    action: str
    small: bool = False  # Low risk: grouped as "small updates" with Accept all.
    edits: tuple = ()  # Fields a person can change: see EDITS.
    rule: str = ""  # The contract date rule it relies on, when one applies: a clause is then required.
    ai: bool = True  # The AI may propose it. The others are worked out by code.
    deadline: bool = False  # Tied to a contract deadline: "Remind me later" is never offered.
    done_records: str = ""  # What "Already done" records as sent, if anything.


KINDS = {
    T.NOTICE_NEEDED: Kind("Give notice", "Start the notice", edits=("aware_on",), rule="notice", done_records="notice"),
    T.LATE_ANSWER_NOTICE: Kind("A late answer may need a notice", "Start the notice", edits=("aware_on",), rule="notice", done_records="notice"),
    T.RFI_NEEDED: Kind("Ask the Engineer (RFI)", "Start the RFI", done_records="rfi"),
    T.RFI_ANSWERED: Kind("This answers your RFI", "Mark answered", small=True, edits=("answered_on",)),
    T.MARK_SENT: Kind("Mark as sent", "Mark as sent", edits=("sent_on",)),
    T.OUT_OF_DATE: Kind("Threadline is out of date", "Update"),
    T.SETTLED_CHECK: Kind("Is this settled?", "Settle it", edits=("outcome",)),
    T.REOPEN_EVENT: Kind("Reopen this event?", "Reopen"),
    T.EFFECTS_ENDED: Kind("Have the effects ended?", "Record the end date", edits=("ended_on",)),
    T.INTERIM_CLAIM_DUE: Kind("Interim claim due", "Open the event", ai=False, deadline=True, done_records="interim_claim"),
    T.FINAL_CLAIM_DUE: Kind("Final claim due", "Open the event", ai=False, deadline=True, done_records="final_claim"),
    T.STATEMENT_DUE: Kind("Monthly statement due", "Open the payment", ai=False, deadline=True),
    T.STATEMENT_SENT: Kind("Is this your monthly statement?", "Mark the statement sent", edits=("sent_on",), ai=False),
    T.IPC_RECEIVED: Kind("Record the IPC", "Record it", edits=("certified_on", "amount"), ai=False),
    T.IPC_LATE: Kind("The IPC is late", "Write follow-up", ai=False, deadline=True),
    T.INVOICE_NEEDED: Kind("No tax invoice sent yet", "Mark the tax invoice sent", edits=("sent_on",), ai=False),
    T.PAYMENT_RECEIVED: Kind("Record a payment received", "Record it", edits=("received_on", "amount"), ai=False),
    T.PAYMENT_LATE: Kind("Payment is late", "Write follow-up", ai=False, deadline=True),
    T.REFUSED_WORK: Kind("Decide on refused work", "Open the payment", ai=False),
    T.WANT_CLAIM: Kind("Do you want to claim?", "Yes, claim", edits=("wants_claim",), ai=False),
    T.DETAILED_CLAIM_DUE: Kind("Detailed claim due", "Open the event", ai=False, deadline=True, done_records="claim"),
    T.LATE_REPLY: Kind("Follow up a late reply", "Open the event", ai=False, deadline=True),
}
CARD_TYPES = list(KINDS)

DISMISS_REASONS = {
    "already_done": "Already done",
    "doesnt_affect_us": "Doesn't affect us",
    "wrong_event": "Wrong event or payment",
    "not_required": "Not required by our contract",
    "other": "Other",
}
REMIND = {"tomorrow": 1, "three_days": 3, "next_week": 7}
OUTCOMES = {key: label for key, label in Issue.Outcome.choices if key != "answered"}
EDITS = {
    "aware_on": ("When you became aware", "date"),
    "answered_on": ("Answered on", "date"),
    "sent_on": ("Date sent", "date"),
    "ended_on": ("When the effects ended", "date"),
    "certified_on": ("Date certified", "date"),
    "received_on": ("Date received", "date"),
    "amount": ("Amount", "number"),
    "outcome": ("How it ended", "choice"),
    "wants_claim": ("Claim?", "choice"),
}


def values(suggestion):
    """The values in force: the person's choice where they made one, otherwise the proposal."""
    return {**suggestion.ai_values, **suggestion.chosen_values}


def visible_sources(suggestion, user):
    """Sources this person can see. Shared suggestions are built from shared records only."""
    ids = [s["item_id"] for s in suggestion.sources]
    seen = {str(item.pk): item for item in shared_items(suggestion.project).filter(pk__in=ids)}
    seen.update({str(item.pk): item for item in Item.objects.filter(pk__in=ids, owner=user)})
    return [(s, seen[s["item_id"]]) for s in suggestion.sources if s["item_id"] in seen]


def due_date(suggestion):
    """The contract deadline a card is about, for ordering and for "never hidden"."""
    if suggestion.payment_id is not None:
        from tracking.payments import due_dates

        due = due_dates(suggestion.payment)
        key = {T.STATEMENT_DUE: "statement", T.IPC_LATE: "ipc", T.PAYMENT_LATE: "payment"}.get(suggestion.type)
        return due.get(key) if key else None
    if suggestion.issue_id is None:
        return None
    rule = {T.DETAILED_CLAIM_DUE: "detailed_claim", T.NOTICE_NEEDED: "notice", T.INTERIM_CLAIM_DUE: "interim_claims",
            T.FINAL_CLAIM_DUE: "final_claim", T.LATE_REPLY: None}.get(suggestion.type)
    if suggestion.type not in (T.DETAILED_CLAIM_DUE, T.NOTICE_NEEDED, T.INTERIM_CLAIM_DUE, T.FINAL_CLAIM_DUE, T.LATE_REPLY):
        return None  # Only cards about a deadline show one.
    deadlines = suggestion.issue.deadlines.filter(status="open").exclude(due_date=None)
    if rule:
        deadlines = deadlines.filter(contract_rule=rule)
    first = deadlines.order_by("due_date").first()
    return first.due_date if first else None


def card(suggestion, user):
    kind = KINDS[suggestion.type]
    sources = visible_sources(suggestion, user)
    chosen = values(suggestion)
    edits = []
    for key in kind.edits:
        label, control = EDITS[key]
        entry = {"key": key, "label": label, "kind": control, "value": chosen.get(key), "ai_value": suggestion.ai_values.get(key)}
        if key == "outcome":
            entry["options"] = [{"id": k, "label": v} for k, v in OUTCOMES.items()]
        if key == "wants_claim":
            entry["options"] = [{"id": "yes", "label": "Yes, claim"}, {"id": "no", "label": "No claim needed"}]
        edits.append(entry)
    due = due_date(suggestion)
    return {
        "id": str(suggestion.pk), "type": suggestion.type, "title": kind.title, "action": kind.action, "small": kind.small,
        "reason": suggestion.reason, "new_evidence": suggestion.new_evidence,
        "event": {"id": str(suggestion.event_id), "title": suggestion.event.title} if suggestion.event_id else None,
        "issue_id": str(suggestion.issue_id) if suggestion.issue_id else None,
        "payment": {"id": str(suggestion.payment_id), "month": f"{suggestion.payment.month:%B %Y}"} if suggestion.payment_id else None,
        "sources": [{"item_id": str(item.pk), "title": item.title, "date": item.occurred_at.date(), "quote": s.get("quote", "")} for s, item in sources],
        "clause": suggestion.clause or None, "changes": suggestion.changes, "edits": edits,
        "edited": bool(suggestion.chosen_values), "due_date": due, "can_remind": not kind.deadline,
        "remind_at": suggestion.remind_at, "dismiss_reasons": [{"id": k, "label": v} for k, v in DISMISS_REASONS.items()],
    }


def showable(suggestion, user):
    """A card shows when it's pending, has a source the person can see, and isn't put off until later."""
    if suggestion.status != AISuggestion.Status.PENDING or suggestion.type not in KINDS:
        return False
    if suggestion.remind_at and suggestion.remind_at > timezone.localdate() and not KINDS[suggestion.type].deadline:
        return False
    return bool(visible_sources(suggestion, user)) or not suggestion.sources


def pending(project, user, event=None):
    found = AISuggestion.objects.filter(project=project, type__in=CARD_TYPES, status=AISuggestion.Status.PENDING)
    if event is not None:
        found = found.filter(event=event)
    found = found.filter(event__binned_at__isnull=True).select_related("event", "issue", "payment").order_by("created_at")
    return [s for s in found if showable(s, user)]


# Proposing -------------------------------------------------------------------------------------------------------

@transaction.atomic
def propose(event, type, *, sources, reason="", clause=None, issue=None, ai_values=None, changes=None, actor=None, payload=None,
            payment=None, key=None):
    """Add a card, or add sources to the open card of the same type: the same thing in several emails is one card.

    A dismissed card only comes back when a source is new, and then it says what's new.
    """
    if type not in KINDS:
        raise ValueError(f"Not a suggestion type: {type}")
    ids = [s["item_id"] for s in sources]
    same = AISuggestion.objects.filter(event=event, type=type, issue=issue, payment=payment).order_by("-created_at")
    if key:
        # A card worked out by code is about one thing, such as one due date: the next interim claim is a new card.
        same = same.filter(payload__key=key)
        payload = {**(payload or {}), "key": key}
    open_card = same.filter(status=AISuggestion.Status.PENDING).first()
    if open_card is not None:
        known = {s["item_id"] for s in open_card.sources}
        added = [s for s in sources if s["item_id"] not in known]
        if added:
            open_card.sources += added
            open_card.evidence_ids = list({*open_card.evidence_ids, *[a["item_id"] for a in added]})
            open_card.save(update_fields=["sources", "evidence_ids"])
        return open_card
    decided = same.exclude(status=AISuggestion.Status.PENDING).first()
    new_evidence = ""
    if decided is not None:
        seen = {str(pk) for pk in decided.evidence_ids}
        fresh = [i for i in ids if i not in seen]
        if not fresh:
            return None  # Nothing new since it was decided.
        titles = Item.objects.filter(pk__in=fresh).values_list("title", flat=True)
        new_evidence = ("New since you last decided: " + ", ".join(titles))[:300] if titles else ""
    suggestion = AISuggestion.objects.create(
        project=(event or payment).project, event=event, issue=issue, payment=payment, type=type, sources=sources, reason=reason[:500],
        clause=clause or {}, ai_values=ai_values or {}, changes=changes or [], evidence_ids=ids, new_evidence=new_evidence,
        item_id=ids[0] if ids else None, payload=payload or {},
    )
    record_audit(actor, "suggestion.proposed", suggestion, company=suggestion.project.company, type=type)
    return suggestion


# Deciding --------------------------------------------------------------------------------------------------------

def _clean_edit(kind, key, value):
    if key not in kind.edits:
        raise ValidationError({key: "This can't be changed here."})
    control = EDITS[key][1]
    if control == "number":
        from tracking.payments import _amount

        return str(_amount(value, key))
    if control == "date":
        try:
            return date.fromisoformat(str(value)).isoformat()
        except ValueError as error:
            raise ValidationError({key: "Choose a date."}) from error
    options = OUTCOMES if key == "outcome" else {"yes": 1, "no": 0}
    if value not in options:
        raise ValidationError({key: "Choose one of the options."})
    return value


@transaction.atomic
def edit(actor, suggestion, changes):
    """Save the person's choices exactly as made. The proposal stays beside them, for undo."""
    kind = KINDS[suggestion.type]
    for key, value in changes.items():
        suggestion.chosen_values[key] = _clean_edit(kind, key, value)
    suggestion.save(update_fields=["chosen_values"])
    record_audit(actor, "suggestion.edited", suggestion, chosen=suggestion.chosen_values, proposed=suggestion.ai_values)
    return suggestion


@transaction.atomic
def undo_edit(actor, suggestion):
    suggestion.chosen_values = {}
    suggestion.save(update_fields=["chosen_values"])
    record_audit(actor, "suggestion.edit_undone", suggestion)
    return suggestion


def _day(value, fallback):
    return date.fromisoformat(value) if value else fallback


def _first_source(suggestion):
    ids = [s["item_id"] for s in suggestion.sources]
    return Item.objects.filter(pk__in=ids).order_by("occurred_at").first()


@transaction.atomic
def accept(actor, suggestion, ticked=None):
    """Do what the card says. Returns where the app should go next, if anywhere."""
    if suggestion.status != AISuggestion.Status.PENDING:
        raise ValidationError({"detail": "This suggestion was already decided."})
    chosen, event, issue = values(suggestion), suggestion.event, suggestion.issue
    first = _first_source(suggestion)
    today = timezone.localdate()
    result = {"event_id": str(event.pk) if event else None}
    t = suggestion.type
    if t in (T.NOTICE_NEEDED, T.LATE_ANSWER_NOTICE):
        issue = issues.start(actor, event, Issue.Kind.NOTICE)
        issues.confirm_aware(actor, issue, _day(chosen.get("aware_on"), first.occurred_at.date() if first else today))
    elif t == T.RFI_NEEDED:
        issue = issues.start(actor, event, Issue.Kind.QUESTION, new=True)
    elif t == T.RFI_ANSWERED:
        issues.answer(actor, issue, _day(chosen.get("answered_on"), first.occurred_at.date() if first else today), first)
    elif t == T.MARK_SENT:
        kind = suggestion.payload.get("kind", SentRecord.Kind.NOTICE)
        from drafting.models import Publication

        publication = Publication.objects.filter(pk=suggestion.payload.get("publication_id"), project=suggestion.project).first()
        sending.mark_sent(actor, suggestion.project, kind=kind, title=publication.title if publication else first.title,
                          sent_on=_day(chosen.get("sent_on"), first.occurred_at.date()), event=event, item=first,
                          publication=publication, recipient=", ".join((first.email.from_to_cc or {}).get("to") or []) if hasattr(first, "email") else "")
    elif t == T.OUT_OF_DATE:
        wanted = set(ticked if ticked is not None else [c["field"] for c in suggestion.changes])
        for change in suggestion.changes:
            if change["field"] in wanted:
                _apply_change(actor, suggestion, change)
    elif t == T.SETTLED_CHECK:
        issues.settle(actor, issue, chosen.get("outcome") or Issue.Outcome.CLAIM_AGREED)
    elif t == T.EFFECTS_ENDED:
        ended = _day(chosen.get("ended_on"), first.occurred_at.date() if first else today)
        existing = milestones.current(event, "effects_ended")
        if existing:
            milestones.correct(actor, existing, ended)
        else:
            milestones.add(actor, event, "effects_ended", ended)
    elif t in PAYMENT_ACTIONS:
        result.update(PAYMENT_ACTIONS[t](actor, suggestion, chosen, first, today) or {})
    elif t == T.REOPEN_EVENT:
        event.status = Event.Status.OPEN
        event.save(update_fields=["status", "updated_at"])
    elif t == T.WANT_CLAIM:
        issues.decide_claim(actor, issue, chosen.get("wants_claim", "yes") == "yes")
    # Claims due and late replies open the event, where the person writes or follows up.
    suggestion.status, suggestion.decided_by, suggestion.decided_at = AISuggestion.Status.ACCEPTED, actor, timezone.now()
    suggestion.issue = issue
    suggestion.save(update_fields=["status", "decided_by", "decided_at", "issue"])
    record_audit(actor, "suggestion.accepted", suggestion, type=t, values=chosen)
    return result


def _statement_sent(actor, suggestion, chosen, first, today):
    from tracking import payments

    payments.record_statement(actor, suggestion.payment, _day(chosen.get("sent_on"), first.occurred_at.date()), item=first)


def _ipc(actor, suggestion, chosen, first, today):
    from tracking import payments

    if not chosen.get("amount"):
        raise ValidationError({"amount": "Enter the certified amount first, with Edit."})
    payments.record_ipc(actor, suggestion.payment, _day(chosen.get("certified_on"), first.occurred_at.date()), chosen["amount"], item=first)


def _invoice(actor, suggestion, chosen, first, today):
    from tracking import payments

    payments.record_invoice(actor, suggestion.payment, _day(chosen.get("sent_on"), today))


def _receipt(actor, suggestion, chosen, first, today):
    from tracking import payments

    if not chosen.get("amount"):
        raise ValidationError({"amount": "Enter the amount received first, with Edit."})
    payments.record_receipt(actor, suggestion.payment, _day(chosen.get("received_on"), first.occurred_at.date()), chosen["amount"], item=first)


def _follow_up(actor, suggestion, chosen, first, today):
    """A follow-up is a response to the email being chased: open it, where Draft response is."""
    return {"item_id": str(first.pk) if first else None, "payment_id": str(suggestion.payment_id)}


def _open_payment(actor, suggestion, chosen, first, today):
    return {"payment_id": str(suggestion.payment_id)}


PAYMENT_ACTIONS = {
    T.STATEMENT_DUE: _open_payment, T.STATEMENT_SENT: _statement_sent, T.IPC_RECEIVED: _ipc, T.IPC_LATE: _follow_up,
    T.INVOICE_NEEDED: _invoice, T.PAYMENT_RECEIVED: _receipt, T.PAYMENT_LATE: _follow_up, T.REFUSED_WORK: _open_payment,
}


def _apply_change(actor, suggestion, change):
    """One ticked line of an out-of-date card."""
    when = date.fromisoformat(change["proposed"])
    if change["field"] == "aware_on" and suggestion.issue:
        issues.confirm_aware(actor, suggestion.issue, when)
    elif change["field"] == "effects_ended_on" and suggestion.event:
        existing = milestones.current(suggestion.event, "effects_ended")
        if existing:
            milestones.correct(actor, existing, when)
        else:
            milestones.add(actor, suggestion.event, "effects_ended", when)


@transaction.atomic
def dismiss(actor, suggestion, reason, done_on=None):
    if reason not in DISMISS_REASONS:
        raise ValidationError({"reason": "Choose a reason."})
    kind = KINDS[suggestion.type]
    if reason == "already_done":
        if done_on is None:
            raise ValidationError({"done_on": "When was it done?"})
        if kind.done_records and suggestion.event:
            # Recorded as sent on that date, so its due date completes and the trail shows it.
            sending.mark_sent(actor, suggestion.project, kind=kind.done_records, title=f"{kind.title} (recorded as already done)",
                              sent_on=done_on, event=suggestion.event)
    suggestion.status, suggestion.decided_by, suggestion.decided_at = AISuggestion.Status.REJECTED, actor, timezone.now()
    suggestion.dismiss_reason, suggestion.done_on = reason, done_on
    suggestion.save(update_fields=["status", "decided_by", "decided_at", "dismiss_reason", "done_on"])
    record_audit(actor, "suggestion.dismissed", suggestion, reason=reason, done_on=str(done_on) if done_on else None)
    return suggestion


@transaction.atomic
def remind_later(actor, suggestion, choice):
    if KINDS[suggestion.type].deadline:
        raise ValidationError({"detail": "A contract deadline can't be put off."})
    if choice not in REMIND:
        raise ValidationError({"choice": "Choose when to be reminded."})
    suggestion.remind_at = timezone.localdate() + timedelta(days=REMIND[choice])
    suggestion.save(update_fields=["remind_at"])
    record_audit(actor, "suggestion.remind_later", suggestion, until=str(suggestion.remind_at))
    return suggestion
