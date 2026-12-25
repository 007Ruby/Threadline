"""Find the events, and payments, most related to a question.

Each event is embedded from its title, description and the titles of its records. Titles say what an
event contains without the noise of full email bodies, and a thin description still gets context.
"""
import hashlib

from pgvector.django import CosineDistance

from records.models import Event, ItemEventLink

MAX_ITEM_TITLES = 30
# Cosine distance runs from 0 (same meaning) to 2. Above this, an event isn't treated as related.
MAX_DISTANCE = 0.75


def embedding_text(event, item_titles):
    lines = [event.title, event.description]
    if item_titles:
        lines.append("Records: " + "; ".join(item_titles[:MAX_ITEM_TITLES]))
    return "\n".join(line for line in lines if line)


def refresh_event_embeddings(project, provider):
    """Re-embed only events whose text changed since last time. No signals or background jobs needed."""
    titles = {}
    # Shared records only: the vectors are used for every member, so a private title must never shape them.
    links = ItemEventLink.objects.filter(event__project=project, unlinked_at__isnull=True, item__private=False).order_by("item__occurred_at")
    for event_id, title in links.values_list("event_id", "item__title"):
        titles.setdefault(event_id, []).append(title)
    stale = []
    for event in Event.files.filter(project=project):
        text = embedding_text(event, titles.get(event.pk, []))
        digest = hashlib.sha256(text.encode()).hexdigest()
        if event.embedding is None or event.embedding_source_hash != digest:
            stale.append((event, text, digest))
    if not stale:
        return 0
    for (event, _, digest), vector in zip(stale, provider.embed([text for _, text, _ in stale])):
        event.embedding, event.embedding_source_hash = vector, digest
    # bulk_update skips updated_at, so refreshing a vector doesn't count as editing the event.
    Event.files.bulk_update([event for event, _, _ in stale], ["embedding", "embedding_source_hash"])
    return len(stale)


def similar_events(project, question, provider, limit=3):
    refresh_event_embeddings(project, provider)
    vector = provider.embed([question])[0]
    return list(
        Event.files.filter(project=project, embedding__isnull=False, binned_at__isnull=True)
        .annotate(distance=CosineDistance("embedding", vector))
        .filter(distance__lt=MAX_DISTANCE)
        .order_by("distance")[:limit]
    )
