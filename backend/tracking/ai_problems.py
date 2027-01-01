"""What the AI got wrong, kept so it can be seen, and trying again when it didn't answer.

Nothing an answer said is stored, only which check it failed: the text could be made up, or private.
"""
from contextvars import ContextVar
from datetime import timedelta

from django.db.models import Count
from django.utils import timezone

from core.background import run_after_commit
from tracking.models import AIProblem

Area, Problem = AIProblem.Area, AIProblem.Problem
SHOWN_FOR = timedelta(days=30)
WAIT, MOST_TRIES = timedelta(minutes=5), 3
_reason = ContextVar("why the last answer was dropped", default=Problem.MALFORMED)


def drop(reason):
    """Say why an answer fails, where the check is made. Returns None, as a check does for an answer that fails."""
    _reason.set(reason)


def start():
    _reason.set(Problem.MALFORMED)


def dropped(project, area):
    """Count the answer just dropped, under the check that dropped it."""
    AIProblem.objects.create(project=project, area=area, problem=_reason.get())
    start()


def no_answer(project, area, event=None):
    """The AI didn't answer. On an event it's shown there, and tried again."""
    open_one = AIProblem.objects.filter(project=project, area=area, event=event, problem=Problem.NO_ANSWER, solved_at=None).first()
    if open_one and event is not None:
        open_one.tries += 1
        open_one.save(update_fields=["tries", "updated_at"])
        return
    AIProblem.objects.create(project=project, area=area, problem=Problem.NO_ANSWER, event=event)


def answered(event):
    AIProblem.objects.filter(event=event, solved_at=None).update(solved_at=timezone.now())


def waiting(event):
    return AIProblem.objects.filter(event=event, problem=Problem.NO_ANSWER, solved_at=None).order_by("created_at").first()


def try_again(event):
    """Read the event's emails again, now."""
    from tracking.suggest_ai import refresh_event_suggestions

    AIProblem.objects.filter(event=event, solved_at=None).update(updated_at=timezone.now())  # So it isn't started twice.
    run_after_commit(refresh_event_suggestions, event.pk)


def retry(project):
    """Try again by itself, a few times, some minutes apart. After that a person presses the button."""
    due = AIProblem.objects.filter(project=project, problem=Problem.NO_ANSWER, solved_at=None, event__binned_at=None, tries__lt=MOST_TRIES, updated_at__lt=timezone.now() - WAIT)
    for problem in due.exclude(event=None).select_related("event"):
        try_again(problem.event)


def counts(project):
    """The last 30 days, for Project details: [{"area", "problem", "count"}], most first."""
    rows = AIProblem.objects.filter(project=project, created_at__gte=timezone.now() - SHOWN_FOR).values("area", "problem").annotate(count=Count("id")).order_by("-count", "area")
    return [{"area": Area(r["area"]).label, "problem": Problem(r["problem"]).label, "count": r["count"]} for r in rows]
