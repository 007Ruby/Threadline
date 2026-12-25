"""The Today page: the few things that need someone, most urgent first.

Overdue items and contract deadlines always show. Other items fill up to five, with the rest behind "Show more".
Low-risk updates are grouped so they can be accepted together. Only what this person may see is listed.
"""
from datetime import timedelta

from django.utils import timezone

from projects.access import can_manage
from records.models import AISuggestion, Deadline
from tracking import suggestions
from tracking.checks import run_checks
from tracking.models import ContractDate
from tracking.rules import BY_KEY

SHOWN = 5
SOON_DAYS = 14


def _deadline(deadline, today):
    return {
        "kind": "deadline", "id": str(deadline.pk), "title": deadline.action, "due_date": deadline.due_date,
        "event": {"id": str(deadline.event_id), "title": deadline.event.title},
        "overdue": deadline.due_date < today, "contract": bool(deadline.contract_rule),
        "pinned": deadline.due_date < today or bool(deadline.contract_rule),
    }


def _filing(suggestion):
    event_ids = suggestion.payload.get("event_ids") or ([str(suggestion.event_id)] if suggestion.event_id else [])
    return {"kind": "filing", "id": str(suggestion.pk), "item": {"id": str(suggestion.item_id), "title": suggestion.item.title},
            "event": {"id": event_ids[0], "title": suggestion.event.title if suggestion.event else ""}}


def today_for(project, user):
    run_checks(project)
    today = timezone.localdate()
    items, small = [], []
    due = Deadline.objects.filter(event__project=project, event__binned_at__isnull=True, status=Deadline.Status.OPEN,
                                  due_date__lte=today + timedelta(days=SOON_DAYS)).select_related("event")
    items += [_deadline(d, today) for d in due]
    for suggestion in suggestions.pending(project, user):
        data = suggestions.card(suggestion, user)
        data.update(kind="suggestion", pinned=False)
        (small if data["small"] else items).append(data)
    # Your own emails Threadline would file: small, and only ever yours.
    filing = AISuggestion.objects.filter(
        project=project, type=AISuggestion.Type.EXISTING_EVENT, status=AISuggestion.Status.PENDING,
        item__owner=user, item__project_unsure=False, item__not_relevant=False, event__isnull=False,
    ).exclude(item__event_links__unlinked_at__isnull=True).select_related("item", "event")
    small += [_filing(s) for s in filing if s.item.binned_at is None]
    if can_manage(user, project):
        for date in ContractDate.objects.filter(project=project, asked_by__isnull=False).select_related("asked_by"):
            items.append({"kind": "ask_manager", "id": str(date.pk), "rule": date.rule, "title": f"Check the contract date: {BY_KEY[date.rule].label}",
                          "asked_by": date.asked_by.display_name or date.asked_by.username, "due_date": None, "pinned": False})
    items.sort(key=lambda i: (not i["pinned"], i.get("due_date") is None, i.get("due_date") or today))
    return {"items": items, "shown": SHOWN, "small": small}


def counts(project, user):
    """For the menu: how many things are waiting, and whether any is overdue."""
    data = today_for(project, user)
    return len(data["items"]) + len(data["small"]), any(i.get("overdue") for i in data["items"])
