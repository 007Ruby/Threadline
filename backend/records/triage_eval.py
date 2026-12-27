"""Measure how well the AI sorts the practice emails, against the answers in core/practice_emails.py.

Each run loads the practice project inside a database transaction, receives every email through the real intake,
scores the suggestion, files the email as the expected answer says (as a person correcting it would, so later
emails see the right events), then rolls everything back. Nothing is kept, and no other project is touched.
"""
import uuid
from dataclasses import asdict, dataclass
from email.message import EmailMessage
from email.utils import format_datetime

from django.db import transaction
from django.utils import timezone

from accounts.models import Company, User
from core import practice_data, practice_emails
from core.scenario import Scenario, load_contract
from projects.models import MailboxConnection
from projects.services import create_project
from records import services
from records.intake import receive_email
from records.models import AISuggestion, Event
from records.triage import PLACEMENT

ADDRESS = "contracts@eval.example"
# New event titles longer than this are reported, as the instructions ask for eight words or fewer.
MAX_TITLE_WORDS = 8
# The fallback's reasons say the AI wasn't available. A run full of those measures nothing.
UNAVAILABLE = "AI wasn't available"
# Decisions made by rules, without the AI: replies, shared references and phishing checks.
RULE_REASONS = ("It replies to", "It mentions", "Looks like phishing")


class _Rollback(Exception):
    """Raised at the end of a run, so the transaction undoes everything."""


@dataclass
class Outcome:
    key: str
    subject: str
    expected: str
    got: str
    correct: bool
    reason: str
    ai_available: bool = True
    # 1.0 is fully right. Between 0 and 1 when only some of the events that were needed were found.
    score: float = 0.0
    # Words in a suggested new event's title, or None for other suggestions.
    title_words: int | None = None

    @property
    def by_rule(self):
        """Decided without asking the AI, so it says nothing about whether the AI answered."""
        return self.reason.startswith(RULE_REASONS)

    @property
    def long_title(self):
        return self.title_words is not None and self.title_words > MAX_TITLE_WORDS

    def as_dict(self):
        return asdict(self)


def _raw(spec):
    message = EmailMessage()
    message["From"] = "Practice sender <sender@uni.example>"
    message["To"] = ADDRESS
    message["Subject"] = spec["subject"]
    message["Message-ID"] = f"<eval-{spec['key']}-{uuid.uuid4().hex}@eval.example>"
    message["Date"] = format_datetime(timezone.now())
    message.set_content(spec["body"])
    return message.as_bytes()


def _setup():
    """A throwaway company, user and practice project. The rollback removes them."""
    tag = uuid.uuid4().hex[:12]
    company = Company.objects.create(name="Triage evaluation (temporary)")
    user = User.objects.create_user(f"eval-{tag}", company)
    project = create_project(user, **practice_data.PROJECT)
    mailbox = MailboxConnection.objects.create(project=project, user=user, address=ADDRESS, connected_at=timezone.now())
    load_contract(user, project, practice_data.PART_PRIORITY)
    scenario = Scenario(practice_data, user, project, mailbox, timezone.now().date(), id_prefix=f"eval-{tag}")
    scenario.load()
    return user, project, mailbox, scenario.events


def _expected_label(expect, events):
    if expect["type"] == "not_relevant":
        return "Not relevant"
    if expect["type"] == "new":
        return f"New event ({expect['title']})"
    joiner = " + " if expect.get("need") == "all" else " or "
    return joiner.join(events[key].title for key in expect["events"])


def _suggested_events(suggestion):
    ids = suggestion.payload.get("event_ids") or [str(suggestion.event_id)]
    return [event for event in Event.files.filter(pk__in=ids) if str(event.pk) in ids]


def _got_label(suggestion):
    if suggestion is None:
        return "No suggestion"
    if suggestion.type == AISuggestion.Type.NOT_RELEVANT:
        return "Not relevant"
    if suggestion.type == AISuggestion.Type.NEW_EVENT:
        return f"New event ({suggestion.payload.get('title', '')})"
    return " + ".join(event.title for event in _suggested_events(suggestion))


def _score(expect, suggestion, events):
    """1.0 when right. For an email needing several events, the share found, minus any wrong extras."""
    if suggestion is None:
        return 0.0
    if expect["type"] == "not_relevant":
        return float(suggestion.type == AISuggestion.Type.NOT_RELEVANT)
    if expect["type"] == "new":
        return float(suggestion.type == AISuggestion.Type.NEW_EVENT)
    if suggestion.type != AISuggestion.Type.EXISTING_EVENT:
        return 0.0
    wanted = {events[key].pk for key in expect["events"]}
    chosen = {event.pk for event in _suggested_events(suggestion)}
    if expect.get("need") != "all":
        return float(suggestion.event_id in wanted and chosen <= wanted)
    found, extra = len(chosen & wanted), len(chosen - wanted)
    return max(0.0, (found - extra) / len(wanted))


def _title_words(suggestion):
    if suggestion is None or suggestion.type != AISuggestion.Type.NEW_EVENT:
        return None
    return len(suggestion.payload.get("title", "").split())


def _file_as_expected(user, project, item, expect, events):
    """Do what a person would after correcting the AI, so the next email sees the right events."""
    if expect["type"] == "not_relevant":
        services.mark_not_relevant(user, item)
        return
    if expect["type"] == "new":
        events[expect["as"]] = services.create_event(user, project, title=expect["title"], type=expect["cause"], type_name=expect.get("cause_name", ""))
        services.link_item(user, item, events[expect["as"]])
        return
    if expect.get("need") == "all":
        services.file_item(user, item, [events[key] for key in expect["events"]])
        return
    services.link_item(user, item, events[expect["events"][0]])


def run_once(emails=None):
    """Sort every practice email once. Returns one Outcome per email."""
    outcomes = []
    try:
        with transaction.atomic():
            user, project, mailbox, events = _setup()
            for spec in emails or practice_emails.EMAILS:
                item, _ = receive_email(mailbox, _raw(spec))
                suggestion = AISuggestion.objects.filter(item=item, type__in=PLACEMENT).order_by("-created_at").first()
                score = _score(spec["expect"], suggestion, events)
                outcomes.append(Outcome(
                    key=spec["key"], subject=spec["subject"],
                    expected=_expected_label(spec["expect"], events), got=_got_label(suggestion),
                    correct=score == 1.0, reason=suggestion.reason if suggestion else "",
                    ai_available=not (suggestion and UNAVAILABLE in suggestion.reason),
                    score=score, title_words=_title_words(suggestion),
                ))
                _file_as_expected(user, project, item, spec["expect"], events)
            raise _Rollback
    except _Rollback:
        pass
    return outcomes


def summarise(runs):
    """Per email, how many runs got it fully right; the accuracy, with partial credit; and long titles."""
    keys = [outcome.key for outcome in runs[0]] if runs else []
    outcomes = [outcome for run in runs for outcome in run]
    per_email = {key: sum(o.correct for o in outcomes if o.key == key) for key in keys}
    possible = len(keys) * len(runs)
    points = sum(o.score for o in outcomes)
    return {
        "per_email": per_email, "correct": sum(per_email.values()), "possible": possible,
        "accuracy": round(100 * points / possible, 1) if possible else 0.0,
        "long_titles": sum(o.long_title for o in outcomes),
        "new_event_titles": sum(o.title_words is not None for o in outcomes),
    }
