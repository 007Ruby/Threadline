"""Freeze what the AI said and relied on, so a report still makes sense after records change."""
import json

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.utils import timezone

from records.selectors import deadline_source

MAX_TEXT = 4000


def _clip(text):
    return (text or "")[:MAX_TEXT]


def _ai_setup():
    return {
        "provider": settings.AI_PROVIDER,
        "chat_model": settings.OPENAI_CHAT_MODEL,
        "contract_context_mode": settings.CONTRACT_CONTEXT_MODE,
    }


def _plain(data):
    """Dates and UUIDs become strings, so the snapshot can be stored as JSON."""
    return json.loads(json.dumps(data, cls=DjangoJSONEncoder))


def _clause_text(chunk):
    return _clip(chunk.text) if chunk else ""


def deadline_snapshot(deadline, user):
    """The due date as the reporting person sees it. A start record they can't see is left out."""
    source = deadline_source(deadline, user)
    return _plain({
        "type": "due_date", "captured_at": timezone.now(), "ai": _ai_setup(), "project": deadline.event.project.name,
        "due_date": source, "status_reason": deadline.status_reason,
        "clause_text": _clause_text(deadline.source_chunk),
        "start_record_text": _clip(deadline.source_item.body) if source["start_record"] else "",
    })


def suggestion_snapshot(suggestion):
    from contracts.models import ContractChunk

    chunk = ContractChunk.objects.filter(pk=suggestion.payload.get("chunk_id")).first()
    return _plain({
        "type": "due_date_suggestion", "captured_at": timezone.now(), "ai": _ai_setup(), "project": suggestion.project.name,
        "event": suggestion.event.title if suggestion.event else "", "suggestion": suggestion.payload,
        "reason": suggestion.reason, "clause_text": _clause_text(chunk),
        "start_record": {"title": suggestion.item.title, "text": _clip(suggestion.item.body)} if suggestion.item else None,
    })


def chat_snapshot(message):
    question = message.thread.messages.filter(role="user", created_at__lte=message.created_at).order_by("-created_at").first()
    return _plain({
        "type": "chat_answer", "captured_at": timezone.now(), "ai": _ai_setup(), "project": message.thread.project.name,
        "question": question.content if question else "", "answer": message.content,
        "citations": [
            {"key": c.key, "label": c.label, "excerpt": _clip(c.excerpt)} for c in message.citations.order_by("key")
        ],
    })
