"""Answer one chat message: build context, ask the AI, then save the answer, its citations and any draft."""
import re

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from assistant.context import ContextBuilder
from assistant.models import ChatContext, ChatMessage, ChatThread, Citation
from assistant.prompts import build_instructions
from assistant.skills import get_skill
from audit.services import record_audit
from records import services as record_services
from records.event_search import similar_events
from records.models import AISuggestion, DocumentVersion, Event, Item

CITATION = re.compile(r"\[([CEIN]\d+)\]")
HISTORY_MESSAGES = 6


def ask(user, project, provider, message, thread=None, skill_key=None, event_ids=()):
    skill = get_skill(skill_key)
    if skill_key and skill is None:
        raise ValidationError({"skill": "This skill doesn't exist."})
    events = list(Event.objects.filter(project=project, pk__in=list(event_ids), binned_at__isnull=True))
    if len(events) != len(set(event_ids)):
        raise ValidationError({"event_ids": "One or more events don't exist in this project."})
    if skill and len(events) > 1:
        raise ValidationError({"event_ids": f"Attach one event for {skill.label}, or none and the chatbot will suggest one."})

    # A skill with no event gets the closest event as a suggestion. The person confirms it.
    suggested = None
    if skill and not events:
        closest = similar_events(project, message, provider, limit=1)
        suggested = closest[0] if closest else None
    focus = [event.pk for event in events] or ([suggested.pk] if suggested else [])

    # Slow AI calls happen outside the transaction, so the database isn't held open.
    history = _history(thread)
    # A skill writes a claim, RFI or letter meant to be shared, so it reads shared records only, even in a private chat.
    context = ContextBuilder(project, user, provider, shared_only=skill is not None).build(message, focus)
    conversation = "\n".join(f"{m.get_role_display()}: {m.content}" for m in history)
    prompt = f"{context.text}\n\n<conversation>\n{conversation}\n</conversation>\n\nQuestion: {message}"
    answer = provider.complete(build_instructions(skill, context.preferences), prompt)
    return _save(user, project, thread, message, answer, context, events, skill, suggested)


def _history(thread):
    if thread is None:
        return []
    return list(reversed(thread.messages.order_by("-created_at")[:HISTORY_MESSAGES]))


@transaction.atomic
def _save(user, project, thread, message, answer, context, events, skill, suggested):
    if thread is None:
        thread = ChatThread.objects.create(project=project, user=user, title=message[:120])
    else:
        thread.save()  # Moves the thread to the top of the list.
    ChatMessage.objects.create(thread=thread, role=ChatMessage.Role.USER, content=message)
    for event in events:
        ChatContext.objects.create(thread=thread, event=event)
    reply = ChatMessage.objects.create(
        thread=thread, role=ChatMessage.Role.ASSISTANT, content=answer,
        # Marked even when nothing private is cited, as the AI could still have paraphrased a private record.
        private_in_reach=any(source.private for source in context.sources.values()),
    )
    for key in dict.fromkeys(CITATION.findall(answer)):
        source = context.sources.get(key)
        if source is None:
            continue  # The model cited a key it wasn't given. It's shown as plain text.
        Citation.objects.create(
            company=project.company, chat_message=reply, key=key, label=source.label[:500], excerpt=source.excerpt,
            private=source.private,
            chunk_id=source.chunk_id if source.kind == "clause" else None,
            event_id=source.event_id if source.kind == "event" else None,
            item_id=source.item_id if source.kind == "item" else None,
            note_id=source.note_id if source.kind == "note" else None,
        )
    draft = None
    if skill and (events or suggested):
        draft = _save_draft(user, project, skill, answer, events[0] if events else None, suggested)
        reply.draft = draft
        reply.save(update_fields=["draft"])
    return thread, reply, draft


def _save_draft(user, project, skill, answer, event, suggested):
    """Save a skill's output as a draft. Nothing is ever sent.

    With an attached event, the person already chose it. Otherwise the closest event is only suggested.
    """
    # Kept private: a chat can read the asker's private records, so its draft starts visible to them alone.
    item = Item.objects.create(
        project=project, type=Item.Type.DOCUMENT, title=f"{skill.label} (draft)", body=answer,
        occurred_at=timezone.now(), created_by=user, owner=user, private=True,
    )
    DocumentVersion.objects.create(item=item, kind=skill.document_kind, body=answer)
    if event:
        record_services.link_item(user, item, event)
    else:
        AISuggestion.objects.create(
            project=project, item=item, type=AISuggestion.Type.EXISTING_EVENT, event=suggested,
            reason="No event was attached, so the chatbot chose the most closely related one.",
        )
    record_audit(user, "draft.created", item, skill=skill.key)
    return item


def draft_state(item):
    """Where a draft is saved, and whether the person has confirmed that event."""
    if item is None:
        return None
    base = {"item_id": str(item.pk), "title": item.title}
    link = item.event_links.filter(unlinked_at__isnull=True).select_related("event").first()
    if link:
        return {**base, "event_id": str(link.event_id), "event_title": link.event.title, "confirmed": True}
    suggestion = item.suggestions.filter(status=AISuggestion.Status.PENDING).select_related("event").first()
    event = suggestion.event if suggestion else None
    return {**base, "event_id": str(event.pk) if event else None, "event_title": event.title if event else None, "confirmed": False}
