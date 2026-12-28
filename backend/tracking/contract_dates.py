"""Confirming and changing contract date rules, and moving the due dates that follow them.

Anyone on the project can agree to the AI's reading of a rule the first time. Only a project manager can type values
or change a rule someone already confirmed, and they see which open due dates will move before it's saved.
"""
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from audit.services import record_audit
from core import confirm
from core.confirm import Question
from contracts.models import ContractChunk
from projects.access import can_manage
from records.models import Deadline
from tracking.models import ContractDate
from tracking.rules import BY_KEY, RULES, STARTS

NO_TARGET = ("suspension_notice", "termination_notice")
FIELDS = ("state", "period_days", "day_basis", "counted_from")


def row(project, rule):
    """The project's row for a rule, made on first use so every rule always has one."""
    if rule not in BY_KEY:
        raise ValidationError({"rule": "Unknown contract date."})
    found, _ = ContractDate.objects.get_or_create(project=project, rule=rule)
    return found


def all_rows(project):
    existing = {date.rule: date for date in ContractDate.objects.filter(project=project).select_related("confirmed_by", "asked_by")}
    return [existing.get(rule.key) or ContractDate(project=project, rule=rule.key) for rule in RULES]


def status(date):
    """One word for the row: confirmed, change_suggested, to_check or empty."""
    if date.confirmed:
        return "change_suggested" if _differs(date, date.suggested) else "confirmed"
    return "to_check" if date.suggested else "empty"


def _differs(date, values, current=None):
    """Whether a reading of the contract differs from the date's, or from the values given. A target isn't a reading."""
    if not values:
        return False
    current = current or {field: getattr(date, field) for field in FIELDS}
    if values.get("state", current["state"]) != current["state"]:
        return True
    if current["state"] != ContractDate.State.PERIOD:
        return False
    return any(values.get(field) != current[field] for field in FIELDS if field in values)


def _days(value):
    if not isinstance(value, int) or isinstance(value, bool) or not 0 < value <= 3650:
        raise ValidationError({"period_days": "Enter the number of days, from 1 to 3650."})
    return value


def clean(values, rule=None):
    """Check a person's values. A period needs a number of days. Otherwise a number is only a person's own target.

    Notices before suspending or terminating never take a target: acting on a guess there can break the contract.
    """
    state = values.get("state")
    if state not in ContractDate.State.values:
        raise ValidationError({"state": "Choose a fixed period, no fixed period, or not found."})
    days = values.get("period_days")
    if state == ContractDate.State.PERIOD or (days is not None and rule not in NO_TARGET):
        days = _days(days)
    else:
        days = None
    basis = values.get("day_basis") or ContractDate.DayBasis.CALENDAR
    if basis not in ContractDate.DayBasis.values:
        raise ValidationError({"day_basis": "Choose calendar or working days."})
    start = values.get("counted_from") or ""
    if start and start not in STARTS:
        raise ValidationError({"counted_from": "Choose what the period is counted from."})
    return {"state": state, "period_days": days, "day_basis": basis, "counted_from": start}


def following(date):
    """Open due dates that still follow this rule: not done, not changed by hand."""
    return Deadline.objects.filter(
        event__project=date.project, contract_rule=date.rule, status=Deadline.Status.OPEN, due_date_override__isnull=True,
    ).select_related("event")


def moves(date, values):
    """Which open due dates would move, and to what, if the rule took these values. Nothing is saved."""
    result = []
    for deadline in following(date):
        before = deadline.due_date
        if values["state"] == ContractDate.State.PERIOD:
            deadline.period_days, deadline.day_basis = values["period_days"], values["day_basis"]
        else:
            deadline.period_days = None
        from records.dates import calculate_due_date

        after = calculate_due_date(deadline.start_date, deadline.period_days, deadline.day_basis)
        if after != before:
            result.append({
                "deadline_id": str(deadline.pk), "event_id": str(deadline.event_id), "event_title": deadline.event.title,
                "action": deadline.action, "from": before.isoformat() if before else None, "to": after.isoformat() if after else None,
            })
    return result


def _move(actor, date):
    """Apply the rule to every due date that follows it, with one history entry each."""
    for deadline in following(date):
        before = deadline.due_date
        deadline.period_days = date.period_days if date.state == ContractDate.State.PERIOD else None
        deadline.day_basis = date.day_basis
        deadline.save()
        if deadline.due_date != before:
            record_audit(actor, "deadline.moved_by_contract_date", deadline, rule=date.rule,
                         due_date={"from": str(before), "to": str(deadline.due_date)})


def _confirm(actor, date, values, *, by_hand, source=None):
    was = {field: getattr(date, field) for field in FIELDS} if date.confirmed else None
    for field in FIELDS:
        setattr(date, field, values[field])
    if source is not None:
        date.source_chunk_id, date.source_label, date.source_quote = source
    date.confirmed_by, date.confirmed_at, date.entered_by_hand = actor, timezone.now(), by_hand
    date.asked_by, date.asked_at = None, None
    if not _differs(date, date.suggested):
        date.suggested = {}  # The suggestion is now the confirmed value, or was replaced by the person's own.
    date.save()
    record_audit(actor, "contract_date.confirmed", date, rule=date.rule, before=was, after=values, by_hand=by_hand)
    if was:
        _move(actor, date)
    from tracking.issues import ensure_for_rule  # Open issues waiting on this rule get their due dates.

    ensure_for_rule(date.project, actor)
    return date


def _check_change_allowed(actor, date):
    """Changing a confirmed rule moves due dates for everyone, so only a manager may."""
    if date.confirmed and not can_manage(actor, date.project):
        raise PermissionDenied("Only a project manager can change a confirmed contract date. Ask a manager.")


def _source(date):
    """Where the AI read it: (chunk, label, quote)."""
    chunk = date.suggested.get("chunk_id")
    return (chunk if chunk and ContractChunk.objects.filter(pk=chunk).exists() else None,
            date.suggested.get("label", "")[:300], date.suggested.get("quote", ""))


@transaction.atomic
def agree(actor, project, rule, preview=False, pick=None):
    """Accept the AI's reading, or pick one of the clauses it said to check. A change to a confirmed rule needs a manager."""
    date = row(project, rule)
    if pick:
        chosen = next((c for c in (date.suggested.get("check") or {}).get("clauses", []) if c["chunk_id"] == str(pick)), None)
        if chosen is None or not chosen["days"]:
            raise ValidationError({"detail": "Enter this one by hand, as the clause gives more than one number of days."})
        date.suggested = {**date.suggested, "state": "period", "period_days": chosen["days"], "day_basis": chosen["basis"], "chunk_id": chosen["chunk_id"],
                          "label": chosen["label"], "quote": chosen["quote"], "check": None}
    if not date.suggested:
        raise ValidationError({"detail": "There's nothing to agree to yet. Enter the period by hand."})
    _check_change_allowed(actor, date)
    values = clean({**date.suggested, "period_days": date.suggested.get("period_days")}, rule)
    if date.target and values["state"] != ContractDate.State.PERIOD:
        values["period_days"], values["day_basis"] = date.target  # A person's own target outlives a new reading.
    if preview:
        return {"moves": moves(date, values) if date.confirmed else []}
    return _confirm(actor, date, values, by_hand=False, source=_source(date))


@transaction.atomic
def agree_all(actor, project):
    """Accept each clear reading that isn't confirmed yet. One a person should check is left. Returns the rules accepted."""
    waiting = [date.rule for date in all_rows(project) if status(date) == "to_check" and not date.suggested.get("check")]
    for rule in waiting:
        agree(actor, project, rule)
    return waiting


@transaction.atomic
def edit(actor, project, rule, values, preview=False):
    """A manager enters or changes the values. The clause link stays, so the quote can still be checked against it.

    What they enter is shown as theirs, never as the contract's words, unless it's exactly what the AI read there.
    """
    if not can_manage(actor, project):
        raise PermissionDenied("Only a project manager can edit contract dates. Ask a manager.")
    date = row(project, rule)
    values = clean(values, rule)
    if preview:
        return {"moves": moves(date, values) if date.confirmed else []}
    if date.suggested and not _differs(date, date.suggested, values):
        return _confirm(actor, date, values, by_hand=False, source=_source(date))
    # Setting a target leaves what the contract says, and where it says it, as they were.
    same = date.confirmed and not _differs(date, values)
    if date.confirmed and date.source_quote and not same:
        confirm.ask(actor, date, [Question(f"terms-{rule}-{values['period_days']}", f"Your contract's words give this one: “{date.source_quote[:200]}”. They only change with a signed amendment, which you can add on the Contract page. Carry on if you're fixing a mistake.")])
    return _confirm(actor, date, values, by_hand=date.entered_by_hand if same else True)


@transaction.atomic
def ask_manager(actor, project, rule):
    """Put the rule on the managers' list. Asking again just updates who asked and when."""
    date = row(project, rule)
    date.asked_by, date.asked_at = actor, timezone.now()
    date.save(update_fields=["asked_by", "asked_at", "updated_at"])
    record_audit(actor, "contract_date.asked", date, rule=rule)
    return date


def for_due_date(project, rule):
    """The confirmed (days, basis) for a new due date, or None when nobody has confirmed the rule."""
    date = ContractDate.objects.filter(project=project, rule=rule).first()
    return date.usable_period if date else None


def count(project, rule, starts, usual_start):
    """How a due date is worked out from a confirmed rule: the date, what it counts from and the contract's words.

    starts holds the day each starting point happened. None when nobody confirmed a period, or its clock hasn't started.
    """
    from records.dates import calculate_due_date

    date = ContractDate.objects.filter(project=project, rule=rule).select_related("confirmed_by").first()
    period = date.usable_period if date else None
    counted_from = (date.counted_from if date else "") or usual_start
    start = starts.get(counted_from)
    if period is None or start is None:
        return None
    days, basis = period
    return {
        "due": calculate_due_date(start, days, basis), "start": start, "counted_from": counted_from, "counted_from_label": STARTS[counted_from],
        "days": days, "basis": basis, "entered_by": date.entered_by, "clause": date.clause,
    }


def target_for(project, rule, start):
    """A person's own target for something the contract sets no time for: {"on", "days", "basis", "by"}, or None."""
    date = ContractDate.objects.filter(project=project, rule=rule).select_related("confirmed_by").first()
    if date is None or date.target is None or start is None:
        return None
    from records.dates import calculate_due_date

    days, basis = date.target
    return {"on": calculate_due_date(start, days, basis), "days": days, "basis": basis, "by": date.set_by}


def is_confirmed(project, rule):
    """Whether someone has settled what the contract says, with or without a number of days."""
    date = ContractDate.objects.filter(project=project, rule=rule).first()
    return bool(date and date.confirmed)
