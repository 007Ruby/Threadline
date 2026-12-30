"""Asking "are you sure?" about something that looks wrong, without ever blocking it.

A service calls ask() with what it noticed. In a request, the first try is refused with the questions, and nothing is
saved. When the person carries on, the app sends the same request again naming the questions they saw, and that's
recorded in the history. A question they haven't seen is always asked, so agreeing to one never agrees to another.

Practice projects, background work and commands aren't a person at a screen, so nothing is asked there.
"""
import hashlib
from contextvars import ContextVar
from dataclasses import dataclass
from urllib.parse import unquote

from rest_framework.exceptions import APIException

from audit.services import record_audit

CONFIRMED, REASON = "X-Confirmed", "X-Reason"
_request = ContextVar("what the person has already agreed to", default=None)


@dataclass(frozen=True)
class Question:
    about: str  # What it's about. With the words, it names the question, so a changed form asks again.
    text: str
    reason: bool = False  # Whether carrying on needs a reason, which goes in the history.

    @property
    def key(self):
        return hashlib.sha1(f"{self.about}|{self.text}".encode()).hexdigest()[:16]


class NeedsConfirming(APIException):
    status_code = 409

    def __init__(self, questions):
        self.detail = {"confirm": [{"key": q.key, "text": q.text, "reason": q.reason} for q in questions]}


def begin(request):
    keys = {key for key in request.headers.get(CONFIRMED, "").split(",") if key}
    return _request.set({"keys": keys, "reason": unquote(request.headers.get(REASON, "")).strip()[:500]})


def end(token):
    _request.reset(token)


def ask(actor, about, questions):
    """Stop for the questions nobody has agreed to yet, or record that the person carried on."""
    seen = _request.get()
    questions = [question for question in questions if question]
    if seen is None or not questions:
        return
    waiting = [q for q in questions if q.key not in seen["keys"] or (q.reason and not seen["reason"])]
    if waiting:
        raise NeedsConfirming(questions)
    reason = seen["reason"] if any(q.reason for q in questions) else ""
    record_audit(actor, "check.carried_on", about, asked=[q.text for q in questions], **({"reason": reason} if reason else {}))
