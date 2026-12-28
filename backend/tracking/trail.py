"""The event's trail: what was sent and received, in the order it happened, with milestones between.

Built on the record timeline (records/selectors.py build_timeline), which already applies who can see what. Drafts
and suggestions never appear. A published document shows as "Published, not marked as sent" until someone marks it.
"""
from django.utils import timezone
from django.db.models import Q

from tracking.models import Milestone, PaymentReceipt, SentRecord


def _published(event):
    """The latest publication of each draft on the event that nobody has marked as sent."""
    from drafting.publishing import published_for

    latest = {}
    for publication in published_for(event.project, event):
        latest.setdefault(publication.draft_id, publication)  # Newest first, so the first per draft is the latest.
    sent_drafts = set(SentRecord.objects.filter(publication__draft_id__in=latest).values_list("publication__draft_id", flat=True))
    return [p for draft_id, p in latest.items() if draft_id not in sent_drafts]


def _party(entry, email):
    """Who it came from, or who it went to, by name."""
    people = email.from_to_cc or {}
    if email.direction == "sent":
        return ", ".join(people.get("to") or [])[:200]
    return (people.get("from") or "")[:200]


def extend(event, user, entries):
    """Add milestones, sent documents and unsent published work to the timeline, and label marked emails."""
    by_id = {entry["id"]: entry for entry in entries}
    # On a payment, its statement and invoice are recorded against the payment itself.
    here = Q(event=event) | Q(payment__file=event)
    marked = SentRecord.objects.filter(here).select_related("item", "item__email")
    from records.models import Item

    for item in Item.objects.filter(pk__in=[e["id"] for e in entries if e["kind"] == "email"]).select_related("email"):
        by_id[str(item.pk)]["party"] = _party(by_id[str(item.pk)], item.email)
    for sent in marked:
        row = {
            "sent_id": str(sent.pk), "document_kind": sent.kind, "document_label": sent.get_kind_display(),
            "received_on": sent.received_on, "method": sent.get_method_display(), "recipient": sent.recipient,
            "publication_id": str(sent.publication_id) if sent.publication_id else None,
        }
        if sent.item_id and str(sent.item_id) in by_id:
            by_id[str(sent.item_id)]["sent_as"] = row  # The email is the document: label its row.
        elif sent.item_id is None:
            entries.append({
                "id": str(sent.pk), "kind": "sent", "date": sent.sent_on, "title": sent.title, "body": "", "status": None,
                "responds_to_id": None, "party": sent.recipient, "publication_id": str(sent.publication_id) if sent.publication_id else None,
                "sent_as": row,
            })
    for milestone in Milestone.objects.filter(here, undone_at__isnull=True).select_related("added_by"):
        entries.append({
            "id": str(milestone.pk), "kind": "milestone", "date": milestone.on_date, "title": milestone.get_kind_display(),
            "milestone_kind": milestone.kind, "body": "", "status": None, "responds_to_id": None,
            "owner": (milestone.added_by.display_name or milestone.added_by.username) if milestone.added_by else "Threadline",
        })
    for receipt in PaymentReceipt.objects.filter(payment__file=event).select_related("added_by"):
        entries.append({
            "id": str(receipt.pk), "kind": "receipt", "date": receipt.received_on, "title": f"{event.project.currency} {receipt.amount:,.2f} received",
            "body": "", "status": None, "responds_to_id": None,
            "owner": (receipt.added_by.display_name or receipt.added_by.username) if receipt.added_by else "Threadline",
        })
    for publication in _published(event):
        entries.append({
            "id": str(publication.pk), "kind": "published", "date": timezone.localtime(publication.created_at).date(), "title": publication.title,
            "document_kind": publication.draft.kind, "body": "", "status": None, "responds_to_id": None,
            "publication_id": str(publication.pk),
        })
    return sorted(entries, key=lambda entry: entry["date"], reverse=True)
