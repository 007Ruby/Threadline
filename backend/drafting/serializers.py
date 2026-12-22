"""How a draft is sent to its author's page."""
from drafting.models import DraftFact
from drafting.services import changes_since_last_version


def _fact(fact):
    data = {
        "key": fact.key, "statement": fact.statement, "quote": fact.quote, "source": fact.source,
        "rejected": fact.rejected, "internal": fact.internal,
    }
    if fact.source == DraftFact.Source.RECORD and fact.item_id:
        link = fact.item.event_links.filter(unlinked_at__isnull=True).first()
        data["record"] = {"id": str(fact.item_id), "title": fact.item.title, "event_id": str(link.event_id) if link else None}
    elif fact.source == DraftFact.Source.CLAUSE and fact.chunk_id:
        part = fact.chunk.part.name if fact.chunk.part else ""
        data["clause"] = {"chunk_id": str(fact.chunk_id), "label": f"{part}, {fact.chunk.heading}".strip(", ")}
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


def draft_data(draft, viewer, number=None):
    versions = list(draft.versions.order_by("number"))
    version = next((v for v in versions if v.number == number), None) if number else (versions[-1] if versions else None)
    facts = {fact.key: fact for fact in draft.facts.select_related("item", "chunk", "chunk__part")}
    home = (
        {"event": {"id": str(draft.event_id), "title": draft.event.title}} if draft.event_id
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
    }
