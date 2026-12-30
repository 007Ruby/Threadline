"""Milestones: adding, correcting and undoing them, and moving the due dates counted from them."""
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from audit.services import record_audit
from core import confirm
from records.models import Deadline
from tracking import guards
from tracking.models import DISPUTE_MILESTONES, EVENT_MILESTONES, PAYMENT_CHOICES, Milestone

# A milestone that starts a period, and the starting point it sets (see tracking/rules.py STARTS).
STARTS_FROM = {"became_aware": "aware", "effects_ended": "effects_ended"}


def current(event, kind):
    """The milestone of this kind in force on the event: the latest one not undone."""
    return event.milestones.filter(kind=kind, undone_at__isnull=True).order_by("-on_date", "-created_at").first()


def recalculate(actor, event, kind):
    """Move open due dates counted from this kind of milestone. Done dates and dates set by hand stay."""
    start = STARTS_FROM.get(kind)
    found = current(event, kind)
    if start is None or found is None:
        return
    due = Deadline.objects.filter(event=event, starts_from=start, status=Deadline.Status.OPEN, due_date_override__isnull=True)
    for deadline in due.exclude(start_date=found.on_date):
        before = deadline.due_date
        deadline.start_date = found.on_date
        deadline.save()
        record_audit(actor, "deadline.moved_by_milestone", deadline, company=event.project.company, milestone=kind,
                     due_date={"from": str(before), "to": str(deadline.due_date)})


@transaction.atomic
def add(actor, event, kind, on_date):
    if kind not in EVENT_MILESTONES + DISPUTE_MILESTONES + (PAYMENT_CHOICES if event.is_payment else []):
        raise ValidationError({"kind": "Choose a milestone from the list."})
    if kind == "effects_ended":
        confirm.ask(actor, event, guards.dates(event.project, "the effects ended", on_date, event.aware_on, "you became aware"))
    milestone = Milestone.objects.create(project=event.project, event=event, kind=kind, on_date=on_date, added_by=actor)
    record_audit(actor, "milestone.added", milestone, company=event.project.company, kind=kind, on_date=str(on_date))
    recalculate(actor, event, kind)
    _issues_follow(actor, event, kind)
    return milestone


def _issues_follow(actor, event, kind):
    """"Effects ended" moves notice issues to their final claim, which brings its due date. The issue stays open."""
    if kind in [*DISPUTE_MILESTONES, "claim_rejected"]:
        from tracking import disputes

        return disputes.follow(actor, event)
    if kind != "effects_ended":
        return
    from tracking.issues import ensure_due_dates
    from tracking.models import Issue

    for issue in Issue.objects.filter(event=event, kind=Issue.Kind.NOTICE, outcome=""):
        ensure_due_dates(issue, actor)


@transaction.atomic
def correct(actor, milestone, on_date):
    before = milestone.on_date
    milestone.on_date = on_date
    milestone.save(update_fields=["on_date", "updated_at"])
    record_audit(actor, "milestone.corrected", milestone, on_date={"from": str(before), "to": str(on_date)})
    recalculate(actor, milestone.event, milestone.kind)
    if milestone.kind != "effects_ended":
        _issues_follow(actor, milestone.event, milestone.kind)
    return milestone


@transaction.atomic
def undo(actor, milestone):
    milestone.undone_at = timezone.now()
    milestone.save(update_fields=["undone_at", "updated_at"])
    record_audit(actor, "milestone.undone", milestone, kind=milestone.kind)
    recalculate(actor, milestone.event, milestone.kind)  # An earlier one of the same kind applies again.
    if milestone.kind != "effects_ended":
        _issues_follow(actor, milestone.event, milestone.kind)
    return milestone
