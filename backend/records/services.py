"""All changes to records. Views call these, so every change gets an audit entry."""
from datetime import date, datetime, time, timezone as dt_timezone

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from audit.services import record_audit
from records.models import AISuggestion, Deadline, Event, Item, ItemEventLink
from records.references import refresh_references
from core import confirm
from records import held, visibility

PLACEMENT = [AISuggestion.Type.EXISTING_EVENT, AISuggestion.Type.NEW_EVENT, AISuggestion.Type.NOT_RELEVANT]


def _decide(actor, suggestions, accepted):
    """Record whether the person agreed with each suggestion. This is how the AI's accuracy can be measured later."""
    for suggestion in suggestions:
        suggestion.status = AISuggestion.Status.ACCEPTED if accepted(suggestion) else AISuggestion.Status.REJECTED
        suggestion.decided_by, suggestion.decided_at = actor, timezone.now()
        suggestion.save()


def _open_placements(item):
    return AISuggestion.objects.filter(item=item, type__in=PLACEMENT, status=AISuggestion.Status.PENDING)


def _auto_not_relevant(item):
    return AISuggestion.objects.filter(
        item=item, type=AISuggestion.Type.NOT_RELEVANT, status=AISuggestion.Status.ACCEPTED, decided_by=None
    )


def _noon_utc(day):
    # Records are date-only for now, and noon keeps the date stable in storage.
    return datetime.combine(day, time(12), tzinfo=dt_timezone.utc)


def _apply(entity, fields):
    """Set fields on a record and return what changed, for the audit entry."""
    changes = {}
    for key, value in fields.items():
        before = getattr(entity, key)
        if before != value:
            changes[key] = {"from": str(before), "to": str(value)}
        setattr(entity, key, value)
    return changes


@transaction.atomic
def create_event(actor, project, from_suggestion=None, change=None, **fields):
    """change is what's known about a variation: its reference, instructed_on, in_writing and how it began."""
    if fields.get("type") != Event.Type.OTHER:
        fields["type_name"] = ""  # Only Other has a name of its own.
    event = Event.objects.create(project=project, **fields)
    if from_suggestion is not None:
        # Remember which event the suggestion became, so filing the email under it counts as agreeing.
        from_suggestion.event = event
        from_suggestion.save(update_fields=["event"])
    record_audit(actor, "event.created", event, from_suggestion=str(from_suggestion.pk) if from_suggestion else None)
    _follow_change(actor, event, change)
    return event


def _follow_change(actor, event, change=None):
    """A variation has a price, an answer and a payment to follow. They're added once, and kept whatever happens to the type."""
    if event.type == Event.Type.VARIATION:
        from tracking import variations  # Imported here: tracking builds on records.

        variations.attach(actor, event, **{"instructed_on": event.aware_on, **(change or {})})


@transaction.atomic
def bin_event(actor, event):
    """Move an event to the Bin. Its records, links and due dates are kept, ready to restore."""
    event.binned_at, event.binned_by = timezone.now(), actor
    event.save(update_fields=["binned_at", "binned_by", "updated_at"])
    record_audit(actor, "event.binned", event)
    return event


@transaction.atomic
def restore_event(actor, event):
    event.binned_at, event.binned_by = None, None
    event.save(update_fields=["binned_at", "binned_by", "updated_at"])
    record_audit(actor, "event.restored", event)
    return event


class StillFiled(ValueError):
    """Only unfiled items go to the Bin. A filed item is removed from its events first."""


class CitedByPublished(ValueError):
    """A published document cites the item, so it must stay shared and filed."""


def _check_not_published(item):
    uses = visibility.published_uses(item)
    if uses:
        names = ", ".join(f"\u201c{title}\u201d" for title in uses)
        raise CitedByPublished(f"It can't be hidden from colleagues, because published work cites it: {names}.")


@transaction.atomic
def bin_item(actor, item):
    if item.event_links.filter(unlinked_at__isnull=True).exists():
        raise StillFiled("Remove it from its events first, then move it to the Bin.")
    item.binned_at, item.binned_by = timezone.now(), actor
    item.save(update_fields=["binned_at", "binned_by", "updated_at"])
    record_audit(actor, "item.binned", item)
    return item


@transaction.atomic
def restore_item(actor, item):
    item.binned_at, item.binned_by = None, None
    item.save(update_fields=["binned_at", "binned_by", "updated_at"])
    record_audit(actor, "item.restored", item)
    return item


@transaction.atomic
def update_event(actor, event, change=None, **fields):
    """change is what's known when the event becomes a variation, as in create_event."""
    if "type" in fields and fields["type"] != Event.Type.OTHER:
        fields["type_name"] = ""  # Only Other has a name of its own, so the history shows it going.
    if fields.get("type", event.type) != event.type:
        # A new cause can bring back a notice or a first step that didn't matter before.
        fields = {"notice_not_needed": False, "first_step_not_needed": False, **fields}
    from tracking import guards  # Imported here: tracking builds on records.

    if fields.get("status") == Event.Status.CLOSED and event.status != Event.Status.CLOSED:
        confirm.ask(actor, event, [guards.left_running(event, "close")])
    elif fields.get("notice_not_needed") and not event.notice_not_needed:
        confirm.ask(actor, event, [guards.left_running(event, "no-notice")])
    changes = _apply(event, fields)
    event.save()
    record_audit(actor, "event.updated", event, **changes)
    _follow_change(actor, event, change)
    return event


@transaction.atomic
def create_manual_item(actor, project, title, body, occurred_on):
    item = Item.objects.create(
        project=project, type=Item.Type.MANUAL, title=title, body=body,
        occurred_at=_noon_utc(occurred_on), created_by=actor, owner=actor,
    )
    refresh_references(item)
    record_audit(actor, "item.created", item)
    return item


@transaction.atomic
def record_action(actor, event, title, body, occurred_on):
    """Record something that really happened, such as a notice being sent."""
    item = Item.objects.create(
        project=event.project, type=Item.Type.ACTION, title=title, body=body,
        occurred_at=_noon_utc(occurred_on), created_by=actor, owner=actor,
    )
    ItemEventLink.objects.create(item=item, event=event, linked_by=actor)
    record_audit(actor, "action.recorded", item, event=str(event.pk))
    return item


def _end_links(links):
    """End links, keeping each as history rather than deleting it. Returns the event IDs they pointed to."""
    ended = []
    for link in links:
        link.unlinked_at = timezone.now()
        link.save()
        ended.append(str(link.event_id))
    return ended


def _end_active_link(item):
    """End every active link. Returns the first, for callers that report one previous event."""
    ended = _end_links(item.event_links.filter(unlinked_at__isnull=True).order_by("linked_at"))
    return ended[0] if ended else None


def suggested_event_ids(suggestion):
    """The events a placement suggestion names: several for an email such as meeting minutes."""
    if suggestion.payload.get("event_ids"):
        return set(suggestion.payload["event_ids"])
    return {str(suggestion.event_id)} if suggestion.event_id else set()


@transaction.atomic
def file_item(actor, item, events, private=None):
    """File an item under exactly these events. Links to other events end; new ones are added.

    Filing shares the item with the project unless private is True. None keeps its current setting.
    Returns the events that are newly linked, so callers can look for due dates in just those.
    """
    if not events:
        raise ValueError("Choose at least one event.")
    if held.held(item):
        confirm.ask(actor, item, [held.question(item)])
        held.looked_at(actor, item)
    chosen = {str(event.pk): event for event in events}
    active = list(item.event_links.filter(unlinked_at__isnull=True).order_by("linked_at"))
    if private and not item.private:
        _check_not_published(item)
    if private is not None:
        item.private = private
    ended = _end_links([link for link in active if str(link.event_id) not in chosen])
    kept = {str(link.event_id) for link in active if str(link.event_id) in chosen}
    added = [event for key, event in chosen.items() if key not in kept]
    for event in added:
        ItemEventLink.objects.create(item=item, event=event, linked_by=actor)
    item.not_relevant = False
    item.project_unsure = False  # Its events belong to a project, so that question is answered.
    item.save()
    # Agreeing means choosing exactly the events the AI named; any change counts as a correction.
    _decide(actor, _open_placements(item), lambda suggestion: suggested_event_ids(suggestion) == set(chosen))
    _decide(actor, _auto_not_relevant(item), lambda suggestion: False)
    record_audit(
        actor, "item.linked", item,
        previous_event=ended[0] if ended else None, event=next(iter(chosen)),
        previous_events=ended, events=list(chosen), private=item.private,
    )
    return added


@transaction.atomic
def set_private(actor, item, private):
    """Keep a filed item private to its owner, or share it with the project."""
    if private and not item.private:
        _check_not_published(item)
    item.private = private
    item.save(update_fields=["private", "updated_at"])
    record_audit(actor, "item.made_private" if private else "item.shared", item)
    return item


@transaction.atomic
def link_item(actor, item, event):
    """File an item under one event only, moving it from any others."""
    file_item(actor, item, [event])
    return item


@transaction.atomic
def unlink_item(actor, item, event=None):
    """Remove an item from one event, or from every event when none is given.

    An item with no events left is unfiled, so it goes back to being private to its owner.
    """
    links = item.event_links.filter(unlinked_at__isnull=True).order_by("linked_at")
    if event is not None:
        links = links.filter(event=event)
    if not item.private and not item.event_links.filter(unlinked_at__isnull=True).exclude(pk__in=links).exists():
        _check_not_published(item)
    ended = _end_links(links)
    record_audit(actor, "item.unlinked", item, previous_event=ended[0] if ended else None, previous_events=ended)
    return item


@transaction.atomic
def mark_not_relevant(actor, item):
    if not item.private and item.event_links.filter(unlinked_at__isnull=True).exists():
        _check_not_published(item)
    previous_id = _end_active_link(item)
    item.not_relevant = True
    item.save()
    _decide(actor, _open_placements(item), lambda suggestion: suggestion.type == AISuggestion.Type.NOT_RELEVANT)
    record_audit(actor, "item.marked_not_relevant", item, previous_event=previous_id)
    return item


@transaction.atomic
def mark_duplicate(actor, item, original):
    """The owner's copy isn't needed, because they can already see the original. It goes to Not relevant."""
    mark_not_relevant(actor, item)
    item.duplicate_of = original
    item.save(update_fields=["duplicate_of", "updated_at"])
    record_audit(actor, "item.marked_duplicate", item, original=str(original.pk))
    return item


@transaction.atomic
def mark_relevant(actor, item):
    """Move an item back to Action required. If the AI filed it as not relevant, that counts as a wrong call."""
    item.not_relevant = False
    item.duplicate_of = None
    item.save()
    _decide(actor, _auto_not_relevant(item), lambda suggestion: False)
    record_audit(actor, "item.marked_relevant", item)
    return item


@transaction.atomic
def add_deadline(actor, event, **fields):
    deadline = Deadline.objects.create(event=event, confirmed_by=actor, **fields)
    record_audit(actor, "deadline.confirmed", deadline, due_date=str(deadline.due_date))
    return deadline


@transaction.atomic
def confirm_due_date(actor, suggestion, **changes):
    """Turn an AI-suggested due date into a confirmed one. The person may change the details first."""
    from contracts.models import ContractChunk

    payload = suggestion.payload
    deadline = add_deadline(
        actor, suggestion.event,
        action=changes.get("action", payload["action"]),
        start_date=changes.get("start_date", date.fromisoformat(payload["start_date"])),
        period_days=changes.get("period_days", payload["period_days"]),
        day_basis=changes.get("day_basis", payload["day_basis"]),
        source_item=suggestion.item,
        source_chunk=ContractChunk.objects.filter(pk=payload.get("chunk_id")).first(),
        source_label=payload.get("clause_label", ""),
        source_quote=payload.get("quote", ""),
        suggestion=suggestion,
    )
    _decide(actor, [suggestion], lambda _: True)
    record_audit(actor, "due_date.suggestion_confirmed", suggestion, deadline=str(deadline.pk), changed=sorted(changes))
    return deadline


@transaction.atomic
def dismiss_due_date(actor, suggestion, reason=""):
    """Reject a suggested due date. It isn't suggested again for the same record and clause."""
    suggestion.payload = {**suggestion.payload, "dismissed_reason": reason}
    _decide(actor, [suggestion], lambda _: False)
    record_audit(actor, "due_date.suggestion_dismissed", suggestion, reason=reason)
    return suggestion


@transaction.atomic
def update_deadline(actor, deadline, **fields):
    status = fields.get("status", deadline.status)
    reason = fields.get("status_reason", deadline.status_reason)
    if status == Deadline.Status.NOT_APPLICABLE and not reason.strip():
        raise ValidationError({"status_reason": "Give a reason when a deadline doesn't apply."})
    if status == Deadline.Status.OPEN:
        fields["status_reason"] = ""  # Reopened, so the old reason no longer applies. The history keeps it.
    if "due_date_override" in fields and fields["due_date_override"] is None:
        fields["override_reason"] = ""  # Back to the calculated date.
    changes = _apply(deadline, fields)
    if {"period_days", "day_basis"} & changes.keys() or deadline.due_date_override:
        # Changed by hand, so a later change to the contract date rule leaves this date alone.
        deadline.contract_rule = ""
    deadline.save()  # Recalculates the due date.
    record_audit(actor, "deadline.updated", deadline, **changes)
    return deadline
