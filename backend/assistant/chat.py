"""Answer one chat message: build context, ask the AI, then save the answer and its citations."""
import re

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from assistant.context import ContextBuilder
from assistant.models import ChatContext, ChatMessage, ChatThread, Citation
from assistant.prompts import build_instructions
from core.figures import missing
from records.models import Event

CITATION = re.compile(r"\[([CEIN]\d+)\]")
HISTORY_MESSAGES = 6
MAX_UNSOURCED = 10


def ask(user, project, provider, message, thread=None, event_ids=()):
    """Answer one question. The chatbot only answers and links; claims, RFIs and responses are written elsewhere."""
    events = list(Event.objects.filter(project=project, pk__in=list(event_ids), binned_at__isnull=True))
    if len(events) != len(set(event_ids)):
        raise ValidationError({"event_ids": "One or more events don't exist in this project."})
    # Slow AI calls happen outside the transaction, so the database isn't held open.
    history = _history(thread)
    context = ContextBuilder(project, user, provider).build(message, [event.pk for event in events])
    conversation = "\n".join(f"{m.get_role_display()}: {m.content}" for m in history)
    prompt = f"{context.text}\n\n<conversation>\n{conversation}\n</conversation>\n\nQuestion: {message}"
    answer = provider.complete(build_instructions(context.preferences), prompt)
    return _save(user, project, thread, message, answer, context, events, conversation)


def _history(thread):
    if thread is None:
        return []
    return list(reversed(thread.messages.order_by("-created_at")[:HISTORY_MESSAGES]))


@transaction.atomic
def _save(user, project, thread, message, answer, context, events, asked=""):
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
        unsourced=missing(CITATION.sub("", answer), f"{context.text}\n{asked}\n{message}", [timezone.localdate()])[:MAX_UNSOURCED],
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
    return thread, reply
