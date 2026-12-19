"""All reads for the API. Every function starts from a project, so results stay inside it."""
from datetime import date, timedelta

from django.db.models import Count, F, Max, Min, OuterRef, Prefetch, Q, Subquery
from django.db.models.functions import Coalesce

from records.dates import calculate_due_date
from records.models import AISuggestion, Deadline, EmailDetail, Event, Item, ItemEventLink

ACTIVE_LINK = Q(item_links__unlinked_at__isnull=True)
OPEN_DEADLINE = Q(deadlines__status=Deadline.Status.OPEN)


def events_with_summary(project):
    next_open = Deadline.objects.filter(event=OuterRef("pk"), status=Deadline.Status.OPEN, due_date__isnull=False)
    # A subquery, so it can't multiply the other counts' joins.
    waiting = (
        AISuggestion.objects.filter(
            event=OuterRef("pk"), type=AISuggestion.Type.DUE_DATE, status=AISuggestion.Status.PENDING,
        ).values("event").annotate(n=Count("pk")).values("n")
    )
    return Event.objects.filter(project=project, binned_at__isnull=True).annotate(
        item_count=Count("item_links", filter=ACTIVE_LINK, distinct=True),
        last_activity=Max("item_links__item__occurred_at", filter=ACTIVE_LINK),
        next_due=Min("deadlines__due_date", filter=OPEN_DEADLINE),
        # The due date behind next_due, so its source can be shown.
        next_due_id=Subquery(next_open.order_by("due_date").values("id")[:1]),
        # Suggested due dates nobody has confirmed or dismissed yet, so the list can point to them.
        suggested_due_date_count=Coalesce(Subquery(waiting[:1]), 0),
    )


def _record(item, fallback_event_id):
    """A record a source points to, with the event it's filed under, for linking straight to it."""
    if item is None:
        return None
    link = item.event_links.filter(unlinked_at__isnull=True).first()
    return {
        "item_id": str(item.pk), "event_id": str(link.event_id if link else fallback_event_id),
        "title": item.title, "date": item.occurred_at.date(),
    }


def due_date_suggestions(event):
    """Due dates the AI suggested for an event, waiting for a person to confirm or dismiss."""
    suggestions = AISuggestion.objects.filter(
        event=event, type=AISuggestion.Type.DUE_DATE, status=AISuggestion.Status.PENDING
    ).select_related("item").order_by("created_at")
    result = []
    for suggestion in suggestions:
        payload = suggestion.payload
        start = date.fromisoformat(payload["start_date"])
        result.append({
            "id": str(suggestion.pk), "action": payload["action"], "start_date": start,
            "period_days": payload["period_days"], "day_basis": payload["day_basis"],
            "due_date": calculate_due_date(start, payload["period_days"], payload["day_basis"]),
            "reason": suggestion.reason, "origin": "suggested",
            "clause": {"chunk_id": payload.get("chunk_id"), "label": payload.get("clause_label", ""), "quote": payload.get("quote", "")},
            "start_record": _record(suggestion.item, event.pk),
        })
    return result


def deadline_source(deadline):
    """Everything behind one due date: the clause, the record that started it, and who confirmed it."""
    suggestion = deadline.suggestion
    clause = None
    if deadline.source_label or deadline.source_quote:
        clause = {"chunk_id": str(deadline.source_chunk_id) if deadline.source_chunk_id else None,
                  "label": deadline.source_label, "quote": deadline.source_quote}
    return {
        "id": str(deadline.pk), "action": deadline.action, "due_date": deadline.due_date, "start_date": deadline.start_date,
        "period_days": deadline.period_days, "day_basis": deadline.day_basis, "status": deadline.status,
        "origin": "ai" if suggestion else "manual", "reason": suggestion.reason if suggestion else "",
        "confirmed_by": deadline.confirmed_by.display_name or deadline.confirmed_by.username,
        "clause": clause, "start_record": _record(deadline.source_item, deadline.event_id),
        "calculated_due_date": deadline.calculated_due_date,
        "override": {"date": deadline.due_date_override, "reason": deadline.override_reason} if deadline.due_date_override else None,
        "event": {"id": str(deadline.event_id), "title": deadline.event.title},
    }


PLACEMENT_TYPES = ["existing_event", "new_event", "not_relevant"]


def visible_links():
    """Links to events that aren't in the Bin. A binned event keeps its links, but they don't show elsewhere."""
    return ItemEventLink.objects.filter(unlinked_at__isnull=True, event__binned_at__isnull=True)


def inbox_items(project):
    active = visible_links().filter(item=OuterRef("pk"))
    # Filed only under binned events: these sit in the Bin with their event, not in the inbox.
    only_in_bin = (
        ItemEventLink.objects.filter(unlinked_at__isnull=True, event__binned_at__isnull=False)
        .exclude(item_id__in=visible_links().values("item_id")).values("item_id")
    )
    suggestions = (
        AISuggestion.objects.filter(type__in=PLACEMENT_TYPES).exclude(status=AISuggestion.Status.REJECTED)
        .select_related("event").order_by("-created_at")
    )
    links = visible_links().select_related("event").order_by("linked_at")
    return (
        Item.objects.filter(project=project, type__in=[Item.Type.MANUAL, Item.Type.EMAIL], binned_at__isnull=True)
        .exclude(pk__in=only_in_bin)
        .select_related("email")
        .prefetch_related(
            Prefetch("suggestions", queryset=suggestions, to_attr="placement_suggestions"),
            # Every event the item is filed under, in the order it was filed.
            Prefetch("event_links", queryset=links, to_attr="active_links"),
            "attachments",
        )
        .annotate(
            active_event_id=Subquery(active.order_by("linked_at").values("event_id")[:1]),
            active_event_title=Subquery(active.order_by("linked_at").values("event__title")[:1]),
        )
        .order_by("-occurred_at", "-added_at")
    )


def item_tab(item):
    """Every item lands in exactly one tab. Emails you sent have their own tab, filed or not."""
    email = getattr(item, "email", None)
    if email is not None and email.direction == EmailDetail.Direction.SENT:
        return "you"
    if item.active_event_id:
        return "filed"
    return "not_relevant" if item.not_relevant else "action"


def _other_events(event, item_ids):
    """For each record, the other events it's also filed under, so its wider context is one click away."""
    others = {}
    links = (
        visible_links().filter(item_id__in=item_ids).exclude(event=event)
        .select_related("event").order_by("linked_at")
    )
    for link in links:
        others.setdefault(link.item_id, []).append({"id": str(link.event_id), "title": link.event.title})
    return others


def build_timeline(event):
    """Everything on an event as one list, newest first, ordered by when it happened."""
    links = list(event.item_links.filter(unlinked_at__isnull=True).select_related("item", "item__email"))
    also_in = _other_events(event, [link.item_id for link in links])
    entries = [
        {
            "id": str(link.item_id),
            "kind": link.item.type,
            "date": link.item.occurred_at.date(),
            "title": link.item.title,
            "body": link.item.body,
            "responds_to_id": str(link.item.responds_to_id) if link.item.responds_to_id else None,
            "status": None,
            # Received or sent, for emails, so the timeline shows who said what.
            "direction": getattr(getattr(link.item, "email", None), "direction", None),
            "also_in": also_in.get(link.item_id, []),
        }
        for link in links
    ]
    for deadline in event.deadlines.exclude(due_date=None):
        entries.append(
            {
                "id": str(deadline.pk),
                "kind": "deadline",
                "date": deadline.due_date,
                "title": deadline.action,
                "body": f"{deadline.period_days} {deadline.get_day_basis_display().lower()} from {deadline.start_date}.",
                "responds_to_id": None,
                "status": deadline.status,
                "status_reason": deadline.status_reason,
                "origin": "ai" if deadline.suggestion_id else "manual",
                # Set when a person changed the date by hand, so the calculated one can be offered back.
                "calculated_date": deadline.calculated_due_date if deadline.due_date_override else None,
            }
        )
    return sorted(entries, key=lambda entry: entry["date"], reverse=True)


def fact_data(fact):
    return {
        "id": str(fact.pk), "kind": fact.kind, "label": fact.label, "value": fact.value, "quote": fact.quote,
        "status": fact.status, "item_id": str(fact.item_id), "item_title": fact.item.title,
        "date": fact.value_date, "number": str(fact.value_number) if fact.value_number is not None else None,
        "currency": fact.currency,
    }


def event_facts(event):
    """The event's facts, dates in order first, then the rest by kind. Records no longer filed here drop out."""
    filed = visible_links().filter(event=event).values("item_id")
    facts = event.facts.filter(item_id__in=filed).select_related("item").order_by("kind", "value_date", "created_at")
    return [fact_data(fact) for fact in facts]


def event_references(event):
    """Every reference in the event's records, in the order they first appear."""
    found = []
    for link in event.item_links.filter(unlinked_at__isnull=True).select_related("item").order_by("item__occurred_at"):
        found += link.item.references
    return list(dict.fromkeys(found))


def bin_contents(project):
    """Binned events with how many records they hold, and binned items, each newest first."""
    events = (
        Event.objects.filter(project=project, binned_at__isnull=False).select_related("binned_by")
        .annotate(item_count=Count("item_links", filter=Q(item_links__unlinked_at__isnull=True)))
        .order_by("-binned_at")
    )
    items = Item.objects.filter(project=project, binned_at__isnull=False).select_related("binned_by", "email").order_by("-binned_at")

    def who(user):
        return user.display_name or user.username if user else ""

    return {
        "events": [
            {"id": str(e.pk), "title": e.title, "binned_at": e.binned_at, "binned_by": who(e.binned_by), "item_count": e.item_count}
            for e in events
        ],
        "items": [
            {
                "id": str(i.pk), "title": i.title, "binned_at": i.binned_at, "binned_by": who(i.binned_by),
                "kind": "email" if hasattr(i, "email") else i.type, "occurred_on": i.occurred_at.date(),
            }
            for i in items
        ],
    }


def morning_brief(project, today):
    items = inbox_items(project)
    return {
        "new_today": items.filter(occurred_at__date=today).count(),
        "decisions_needed": items.filter(active_event_id__isnull=True, not_relevant=False).count(),
        "due_soon": Deadline.objects.filter(
            event__project=project,
            event__binned_at__isnull=True,
            status=Deadline.Status.OPEN,
            due_date__range=(today, today + timedelta(days=7)),
        ).count(),
    }


def calendar_month(project, year, month):
    """Group a month's activity by date. Due dates come first, as they matter most."""
    first = date(year, month, 1)
    last = (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    days = {}

    def day(value):
        return days.setdefault(value.isoformat(), {"entries": [], "items": []})

    deadlines = Deadline.objects.filter(
        event__project=project, event__binned_at__isnull=True, status=Deadline.Status.OPEN, due_date__range=(first, last)
    )
    for deadline in deadlines:
        day(deadline.due_date)["entries"].append(
            {"id": str(deadline.pk), "kind": "due", "label": f"Due: {deadline.action}", "event_id": str(deadline.event_id)}
        )
    for event in Event.objects.filter(project=project, binned_at__isnull=True, occurred_on__range=(first, last)):
        day(event.occurred_on)["entries"].append(
            {"id": str(event.pk), "kind": "event", "label": f"Event: {event.title}", "event_id": str(event.pk)}
        )
    actions = ItemEventLink.objects.filter(
        item__project=project,
        item__type=Item.Type.ACTION,
        item__occurred_at__date__range=(first, last),
        unlinked_at__isnull=True,
        event__binned_at__isnull=True,
    ).annotate(item_title=F("item__title"), occurred_at=F("item__occurred_at"))
    for link in actions:
        day(link.occurred_at.date())["entries"].append(
            {"id": str(link.item_id), "kind": "action", "label": link.item_title, "event_id": str(link.event_id)}
        )
    for item in inbox_items(project).filter(occurred_at__date__range=(first, last)):
        day(item.occurred_at.date())["items"].append(
            {"id": str(item.pk), "title": item.title, "event_id": str(item.active_event_id) if item.active_event_id else None}
        )
    return days
