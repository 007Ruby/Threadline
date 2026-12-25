"""How a draft is sent to its author's page."""
from drafting.models import DraftFact
from drafting.services import changes_since_last_version
from drafting.sources import clause_label


def _fact(fact):
    data = {
        "key": fact.key, "statement": fact.statement, "quote": fact.quote, "source": fact.source,
        "rejected": fact.rejected, "internal": fact.internal,
    }
    if fact.source == DraftFact.Source.RECORD and fact.item_id:
        link = fact.item.event_links.filter(unlinked_at__isnull=True).first()
        data["record"] = {"id": str(fact.item_id), "title": fact.item.title, "event_id": str(link.event_id) if link else None}
    elif fact.source == DraftFact.Source.CLAUSE and fact.chunk_id:
        data["clause"] = {"chunk_id": str(fact.chunk_id), "label": clause_label(fact.chunk.part.name if fact.chunk.part else "", fact.chunk.heading)}
    return data


def _sentence(sentence, facts):
    used = [facts[k] for k in sentence["facts"] if k in facts]
    sourced = [f for f in used if f.source != DraftFact.Source.COMMENT]
    return {
        "id": sentence["id"], "text": sentence["text"], "facts": [f.key for f in used],
        # Highlighted for the author: nothing on file supports it, or only their own comments do.
        "unsourced": not sourced, "from_comments": any(f.source == DraftFact.Source.COMMENT for f in used),
        # Greyed out and struck through: it relies on a fact the author rejected.
        "rejected": any(f.rejected for f in used),
    }


def home_of(event):
    """Where a document lives, for links: an event, or a payment."""
    ref = {"id": str(event.pk), "title": event.title}
    return {**ref, "payment_id": str(event.payment.pk)} if event.is_payment else ref


def draft_data(draft, viewer, number=None):
    versions = list(draft.versions.order_by("number"))
    version = next((v for v in versions if v.number == number), None) if number else (versions[-1] if versions else None)
    facts = {fact.key: fact for fact in draft.facts.select_related("item", "chunk", "chunk__part")}
    home = (
        {"event": home_of(draft.event)} if draft.event_id
        else {"item": {
            "id": str(draft.item_id), "title": draft.item.title, "private": draft.item.private,
            "events": [
                {"id": str(link.event_id), "title": link.event.title}
                for link in draft.item.event_links.filter(unlinked_at__isnull=True, event__binned_at__isnull=True).select_related("event")
            ],
        }}
    )
    return {
        "id": str(draft.pk), "kind": draft.kind, "title": draft.title, "status": draft.status, "error": draft.error,
        **home,
        "follow_up": draft.follow_up, "follow_up_suggested": draft.follow_up_suggested,
        "versions": [v.number for v in versions],
        "latest": versions[-1].number if versions else None,
        "version": {
            "number": version.number, "note": version.note, "created_at": version.created_at,
            # Facts rejected when this version was written: one restored since stays listed until the next redraft.
            "rejected_facts": list(version.rejected_facts),
            "sections": [
                {"heading": s.get("heading", ""), "sentences": [_sentence(x, facts) for x in s["sentences"]]}
                for s in version.content.get("sections", [])
            ],
        } if version else None,
        "facts": {key: _fact(fact) for key, fact in facts.items()},
        "comments": [
            {"id": str(c.pk), "text": c.text, "upload_name": c.upload_name, "used": bool(versions) and str(c.pk) in versions[-1].comments_used}
            for c in draft.comments.order_by("created_at")
        ],
        "can_redraft": draft.status != draft.Status.WRITING and (changes_since_last_version(draft) or draft.status == draft.Status.FAILED),
        "stronger": draft.stronger,
        "publications": [
            {"id": str(p.pk), "number": p.number, "version": p.version.number, "published_at": p.created_at}
            for p in draft.publications.select_related("version").order_by("number")
        ],
    }


def _published_fact(fact):
    data = {k: fact[k] for k in ("statement", "quote", "source", "internal")}
    if fact.get("item_id"):
        data["record"] = {"id": fact["item_id"], "title": fact["item_title"]}
    if fact.get("chunk_id"):
        data["clause"] = {"chunk_id": fact["chunk_id"], "label": fact["label"]}
    return data


def publication_data(publication, viewer, full=True):
    """A published version, for anyone on the project. Removed links were taken out when it was published."""
    draft = publication.draft
    data = {
        "id": str(publication.pk), "number": publication.number, "kind": draft.kind, "title": publication.title,
        "published_at": publication.created_at, "published_by": publication.published_by.display_name or publication.published_by.username,
        "mine": publication.published_by_id == viewer.pk, "draft_id": str(draft.pk) if draft.author_id == viewer.pk else None,
        "event": home_of(draft.event) if draft.event_id else None,
        "item_id": str(draft.item_id) if draft.item_id else None,
        "sent_version": {"id": str(publication.sent_item_id), "title": publication.sent_item.title} if publication.sent_item_id else None,
        "latest": not draft.publications.filter(number__gt=publication.number).exists(),
    }
    if full:
        data["sections"] = publication.content.get("sections", [])
        data["facts"] = {key: _published_fact(fact) for key, fact in publication.facts.items()}
    return data
