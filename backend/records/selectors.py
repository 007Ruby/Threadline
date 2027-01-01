"""All reads for the API. Every function starts from a project, so results stay inside it.

Functions that show items take the person asking, and show only what records/visibility.py lets them see.
"""
from datetime import date, timedelta

from django.utils import timezone
from django.db.models import Count, Exists, F, Max, Min, OuterRef, Prefetch, Q, Subquery
from django.db.models.functions import Coalesce

from records.dates import calculate_due_date
from records.models import AISuggestion, Deadline, EmailDetail, Event, Item, ItemEventLink
from records.visibility import link_visible_to, visible_items

ACTIVE_LINK = Q(item_links__unlinked_at__isnull=True)
OPEN_DEADLINE = Q(deadlines__status=Deadline.Status.OPEN)


def _person_name(user):
    return (user.display_name or user.username) if user else ""


def events_with_summary(project, user):
    from tracking.models import Issue  # Imported here: tracking builds on records.
    from tracking.suggestions import CARD_TYPES

    next_open = Deadline.objects.filter(event=OuterRef("pk"), status=Deadline.Status.OPEN, due_date__isnull=False)
    # A subquery, so it can't multiply the other counts' joins.
    waiting = (
        AISuggestion.objects.filter(
            event=OuterRef("pk"), type__in=CARD_TYPES, status=AISuggestion.Status.PENDING,
        ).values("event").annotate(n=Count("pk")).values("n")
    )
    # Only records this person can see count, so a colleague's private record leaves no trace.
    seen = ACTIVE_LINK & (Q(item_links__item__owner=user) | Q(item_links__item__private=False))
    disputed = Issue.objects.filter(event=OuterRef("pk"), rejection_disputed=True, outcome="")
    return Event.objects.filter(project=project, binned_at__isnull=True).select_related("variation__asked_for_in").annotate(
        in_dispute=Exists(disputed),
        item_count=Count("item_links", filter=seen, distinct=True),
        last_activity=Max("item_links__item__occurred_at", filter=seen),
        next_due=Min("deadlines__due_date", filter=OPEN_DEADLINE),
        # The due date behind next_due, so its source can be shown.
        next_due_id=Subquery(next_open.order_by("due_date").values("id")[:1]),
        # Suggestion cards nobody has decided yet, so the list can point to them.
        suggestion_count=Coalesce(Subquery(waiting[:1]), 0),
    )


def _record(item, fallback_event_id, user):
    """A record a source points to, with the event it's filed under, for linking straight to it.

    None when the person can't see the record, so a source never reveals a colleague's private item.
    """
    if item is None or not (item.owner_id == user.pk or (not item.private and item.event_links.filter(unlinked_at__isnull=True).exists())):
        return None
    link = item.event_links.filter(unlinked_at__isnull=True).first()
    return {
        "item_id": str(item.pk), "event_id": str(link.event_id if link else fallback_event_id),
        "title": item.title, "date": item.day,
    }


def due_date_suggestions(event, user):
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
            "start_record": _record(suggestion.item, event.pk, user),
        })
    return result


def deadline_source(deadline, user):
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
        "clause": clause, "start_record": _record(deadline.source_item, deadline.event_id, user),
        "calculated_due_date": deadline.calculated_due_date,
        "override": {"date": deadline.due_date_override, "reason": deadline.override_reason} if deadline.due_date_override else None,
        "event": {"id": str(deadline.event_id), "title": deadline.event.title},
    }


PLACEMENT_TYPES = ["existing_event", "new_event", "not_relevant"]


def visible_links():
    """Links to events that aren't in the Bin. A binned event keeps its links, but they don't show elsewhere."""
    return ItemEventLink.objects.filter(unlinked_at__isnull=True, event__binned_at__isnull=True)


def inbox_items(project, user):
    """The person's own items: an inbox only ever holds emails from their own mailbox and records they made.

    Two lists span all of the person's projects, so they appear in every project's inbox: emails waiting for a
    project, and their Not relevant list.
    """
    projects = Q(project=project) | Q(project__memberships__user=user, project__deleted_at__isnull=True)
    here = Q(project=project, project_unsure=False, not_relevant=False)
    everywhere = Q(project_unsure=True) | Q(not_relevant=True)
    mine = Item.objects.filter(owner=user).filter(pk__in=Item.objects.filter(projects).values("pk"))
    return _with_placement(mine.filter(here | everywhere))


def seen_items(project, user):
    """Every inbox-style item the person can see, theirs or shared, for opening one by its ID."""
    return _with_placement(visible_items(user, project))


def _with_placement(items):
    """Emails and manual records, with their suggestions, events and attachments, newest first."""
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
        items.filter(type__in=[Item.Type.MANUAL, Item.Type.EMAIL], binned_at__isnull=True)
        .exclude(pk__in=only_in_bin)
        .select_related("email", "owner", "duplicate_of", "project")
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
    """Every item lands in exactly one tab. Emails you sent have their own tab, filed or not.

    Once you've filed an email or set it aside, it no longer waits for a project.
    """
    if item.project_unsure and not item.not_relevant and not item.active_event_id:
        return "choose_project"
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


def build_timeline(event, user):
    """Everything that has happened on an event, as far as the person can see, newest first. What's due is in What's next."""
    links = list(
        event.item_links.filter(unlinked_at__isnull=True).filter(link_visible_to(user))
        .select_related("item", "item__email", "item__owner").prefetch_related("item__attachments")
    )
    also_in = _other_events(event, [link.item_id for link in links])
    entries = [
        {
            "id": str(link.item_id),
            "kind": link.item.type,
            "date": link.item.day,
            "title": link.item.title,
            "body": link.item.body,
            "responds_to_id": str(link.item.responds_to_id) if link.item.responds_to_id else None,
            "status": None,
            # Received or sent, for emails, so the timeline shows who said what.
            "direction": getattr(getattr(link.item, "email", None), "direction", None),
            "also_in": also_in.get(link.item_id, []),
            # Who it belongs to, whether it's theirs to change, and whether only they can see it.
            "owner": _person_name(link.item.owner),
            "mine": link.item.owner_id == user.pk,
            "private": link.item.private,
            "files": [{"id": str(a.pk), "filename": a.filename} for a in link.item.attachments.all()],
        }
        for link in links
    ]
    return sorted(entries, key=lambda entry: entry["date"], reverse=True)


def event_references(event, user):
    """Every reference in the event's records the person can see, in the order they first appear."""
    found = []
    links = event.item_links.filter(unlinked_at__isnull=True).filter(link_visible_to(user)).select_related("item")
    for link in links.order_by("item__occurred_at"):
        found += link.item.references
    return list(dict.fromkeys(found))


def bin_contents(project, user):
    """Binned events with how many records the person can see in them, and their own binned items, newest first."""
    from tracking.homes import reference  # Imported here: tracking builds on records.

    seen = Q(item_links__unlinked_at__isnull=True) & (Q(item_links__item__owner=user) | Q(item_links__item__private=False))
    events = (
        Event.files.filter(project=project, binned_at__isnull=False).select_related("binned_by")
        .annotate(item_count=Count("item_links", filter=seen))
        .order_by("-binned_at")
    )
    # Only unfiled items can be binned, and unfiled items are private, so each person sees only their own.
    items = (
        Item.objects.filter(project=project, owner=user, binned_at__isnull=False)
        .select_related("binned_by", "email").order_by("-binned_at")
    )

    def who(user):
        return user.display_name or user.username if user else ""

    return {
        "events": [
            {**reference(e), "binned_at": e.binned_at, "binned_by": who(e.binned_by), "item_count": e.item_count}
            for e in events
        ],
        "items": [
            {
                "id": str(i.pk), "title": i.title, "binned_at": i.binned_at, "binned_by": who(i.binned_by),
                "kind": "email" if hasattr(i, "email") else i.type, "occurred_on": i.day,
            }
            for i in items
        ],
    }


def morning_brief(project, today, user):
    items = inbox_items(project, user)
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


PAYMENT_DUE = {"statement": "IPA", "ipc": "IPC", "payment": "Payment"}


def _payment_dates(project, first, last):
    """The date each open payment is waiting for, when it falls in the month."""
    from tracking import payments
    from tracking.models import Payment

    waiting = {"statement_due": "statement", "waiting_ipc": "ipc", "tax_invoice": "payment", "waiting_payment": "payment"}
    for payment in Payment.objects.filter(project=project, closed_on__isnull=True):
        key = waiting[payments.stage(payment)]
        due = payments.due_dates(payment)[key]
        if due and first <= due <= last:
            yield payment, key, due


def calendar_month(project, year, month, user):
    """Group a month's activity by date. Due dates come first, as they matter most."""
    from tracking import event_next, payments, variation_next, why  # Imported here: tracking builds on records.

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
    for payment, key, due in _payment_dates(project, first, last):
        day(due)["entries"].append(
            {"id": f"{payment.pk}-{key}", "kind": "due", "label": f"Due: {PAYMENT_DUE[key]}, {payment.month:%B}", "event_id": None,
             "payment_id": str(payment.pk), "why": why.of_payment(payment, payments.RULE_FOR_DUE[key])}
        )
    for variation, step, why_date in variation_next.dates(project, user, first, last):
        day(step["due_date"])["entries"].append(
            {"id": step["id"], "kind": "due", "label": f"Due: {step['short']}", "event_id": str(variation.event_id), "why": why_date}
        )
    for event, step, why_date in event_next.dates(project, user, first, last):
        day(step["due_date"])["entries"].append({"id": step["id"], "kind": "due", "label": f"Due: {step['short']}", "event_id": str(event.pk), "why": why_date})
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
    ).filter(link_visible_to(user)).annotate(item_title=F("item__title"), occurred_at=F("item__occurred_at"))
    for link in actions:
        day(timezone.localtime(link.occurred_at).date())["entries"].append(
            {"id": str(link.item_id), "kind": "action", "label": link.item_title, "event_id": str(link.event_id)}
        )
    for item in inbox_items(project, user).filter(occurred_at__date__range=(first, last)):
        day(item.day)["items"].append(
            {"id": str(item.pk), "title": item.title, "event_id": str(item.active_event_id) if item.active_event_id else None}
        )
    return days
