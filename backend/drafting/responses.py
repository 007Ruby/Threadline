"""What the AI may read for an email response. Only the email's owner sees a response until the email is filed and
shared, so what it reads depends on the email:

- Unfiled: the email, its attachments, the earlier thread the owner can see, the contract, and the shared records of
  the project's events that seem related. The AI is told those events are only possibly related.
- Filed and shared: the email, the contract and its events' shared records.
- Filed and private: the same, with the private email itself.

It never reads the owner's other private items, or anything a colleague hasn't shared.
"""
from drafting.sources import Sources, add_clauses, add_comments, add_records
from records.event_search import similar_events
from records.models import EmailDetail, Item
from records.selectors import visible_links
from records.visibility import links_for_audience, shared_items

MAX_THREAD = 10
MAX_RELATED_EVENTS = 3

UNFILED_NOTE = (
    "This response would be more accurate if the email was filed, because Threadline would know exactly which event "
    "it belongs to."
)
PRIVATE_NOTE = (
    "This response doesn't include context from your other private emails. To add any, include the details in the "
    "comments section."
)


class CannotRespond(Exception):
    pass


def check_can_respond(user, item):
    """Only the email's owner drafts a response, and never to an email flagged as possible phishing."""
    if item.type != Item.Type.EMAIL or item.binned_at is not None:
        raise CannotRespond("Responses can only be drafted for emails.")
    if item.owner_id != user.pk:
        raise CannotRespond("Only the person whose mailbox has this email can draft a response.")
    if item.suspicious_reason:
        raise CannotRespond("This email may be phishing, so Threadline won't draft a response to it.")


def _active_events(item):
    links = item.event_links.filter(unlinked_at__isnull=True, event__binned_at__isnull=True).select_related("event")
    return [link.event for link in links]


def _earlier_thread(item):
    """The emails this one replies to, oldest first, as far back as the owner can see: their own, or shared."""
    shared = set(shared_items(item.project).values_list("pk", flat=True))
    thread, parent, seen = [], item.responds_to, {item.pk}
    while parent is not None and parent.pk not in seen and len(thread) < MAX_THREAD:
        seen.add(parent.pk)
        if parent.owner_id == item.owner_id or parent.pk in shared:
            thread.append(parent)
        parent = parent.responds_to
    return thread[::-1]


def _shared_records(events):
    links = (
        visible_links().filter(event__in=events).filter(links_for_audience())
        .select_related("item", "item__email").order_by("item__occurred_at")
    )
    return [link.item for link in links]


def response_sources(draft, provider):
    item = draft.item
    sources = Sources()
    add_records(sources, [item], draft.project)  # The email being answered is always R1.
    events = _active_events(item)
    question = f"{item.title} {item.body[:500]}"
    if events:
        add_records(sources, _shared_records(events), draft.project)
        about = "Filed under: " + "; ".join(f"{event.title}" for event in events)
        if item.private:
            sources.note = PRIVATE_NOTE
    else:
        # Unfiled: the earlier thread, then the shared history of events that seem related.
        add_records(sources, _earlier_thread(item), draft.project)
        related = similar_events(draft.project, question, provider, limit=MAX_RELATED_EVENTS)
        add_records(sources, _shared_records(related), draft.project)
        about = (
            "This email isn't filed under an event. These events may be related, but that isn't confirmed, so never "
            "state that the email belongs to one: " + ("; ".join(e.title for e in related) or "none found")
        )
        sources.note = UNFILED_NOTE
    add_clauses(sources, draft.project, provider, question)
    add_comments(sources, draft)
    sent = item.email.direction == EmailDetail.Direction.SENT
    sources.preface = (
        f"<email_to_answer>\nR1, {'sent by the author' if sent else 'received by the author'}. {about}\n</email_to_answer>"
    )
    return sources
