"""The Today page: a link to each event, variation and payment that needs someone, most urgent first.

Each shows only its top thing from What's next, so the page is short and the detail stays where the work is. Anything
that's just waiting on someone else is left off. Low-risk updates are grouped so they can be accepted together.
"""
from django.utils import timezone

from projects.access import can_manage
from records.models import AISuggestion, Event
from tracking import suggestions, variation_next, whats_next
from tracking.checks import check_payments
from tracking.models import ContractDate
from tracking.rules import BY_KEY

SHOWN = 5


def _filing(suggestion):
    event_ids = suggestion.payload.get("event_ids") or ([str(suggestion.event_id)] if suggestion.event_id else [])
    return {"kind": "filing", "id": str(suggestion.pk), "reason": suggestion.reason,
            "item": {"id": str(suggestion.item_id), "title": suggestion.item.title, "date": suggestion.item.occurred_at.date()},
            "event": {"id": event_ids[0], "title": suggestion.event.title if suggestion.event else ""}}


def _row(entry, ref, more):
    """One link: what to do, and where. short already names a payment's month or a variation."""
    due = entry["due_date"]
    return {"id": entry["id"], "title": entry.get("short") or (entry.get("subject") if due else None) or entry["title"], "text": entry["text"],
            "holder": entry["holder"], "due_date": due, "overdue": bool(due and due < timezone.localdate()), "more": more,
            # What it's about, so its unfamiliar word can be explained.
            "kind": entry["kind"], "document": entry.get("document"), "subject": entry.get("subject"), "can_end_effects": entry.get("can_end_effects", False),
            "card_type": entry["card"]["type"] if entry["kind"] == "card" else None, **ref}


def _events(project, user):
    for event in Event.objects.filter(project=project, binned_at__isnull=True, status=Event.Status.OPEN):
        # Small updates have their own Accept all, and a contract date is asked about on the event itself.
        found = [e for e in whats_next.for_event(event, user)["items"]
                 if not e["waiting"] and e["kind"] != "contract_date" and not (e["kind"] == "card" and e["card"]["small"])]
        if found:
            yield found[0], {"event": {"id": str(event.pk), "title": event.title}}, len(found) - 1


def today_for(project, user):
    check_payments(project, timezone.localdate())
    found = list(_events(project, user))
    found += [(e, {"payment": e["payment"]}, e["more"]) for e in whats_next.for_payments(project, user) if e["kind"] != "contract_date"]
    found += [(e, {"variation": e["variation"]}, e["more"]) for e in variation_next.for_variations(project, user)]
    small = [{**suggestions.card(s, user), "kind": "suggestion"} for s in suggestions.pending(project, user) if suggestions.KINDS[s.type].small]
    # Your own emails Threadline would file: small, and only ever yours.
    filing = AISuggestion.objects.filter(
        project=project, type=AISuggestion.Type.EXISTING_EVENT, status=AISuggestion.Status.PENDING,
        item__owner=user, item__project_unsure=False, item__not_relevant=False, event__isnull=False,
    ).exclude(item__event_links__unlinked_at__isnull=True).select_related("item", "event")
    small += [_filing(s) for s in filing if s.item.binned_at is None]
    asked = []
    if can_manage(user, project):
        asked = [{"rule": date.rule, "label": BY_KEY[date.rule].label, "asked_by": date.asked_by.display_name or date.asked_by.username}
                 for date in ContractDate.objects.filter(project=project, asked_by__isnull=False).select_related("asked_by")]
    return {"items": [_row(*row) for row in sorted(found, key=lambda row: whats_next.order(row[0]))], "shown": SHOWN, "small": small, "asked": asked}
