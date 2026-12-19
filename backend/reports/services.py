from django.db import transaction
from django.utils import timezone

from audit.services import record_audit
from reports.models import AIReport
from reports.snapshots import chat_snapshot, deadline_snapshot, suggestion_snapshot


@transaction.atomic
def report(user, kind, *, deadline=None, suggestion=None, chat_message=None, comment="", escalate=False):
    """Save a report, or update the person's earlier report on the same thing."""
    target = deadline or suggestion or chat_message
    if deadline:
        snapshot, project = deadline_snapshot(deadline, user), deadline.event.project
    elif suggestion:
        snapshot, project = suggestion_snapshot(suggestion), suggestion.project
    else:
        snapshot, project = chat_snapshot(chat_message), chat_message.thread.project
        chat_message.rating, chat_message.rating_reason = -1, comment
        chat_message.save(update_fields=["rating", "rating_reason"])
    found, created = AIReport.objects.update_or_create(
        user=user, kind=kind, deadline=deadline, suggestion=suggestion, chat_message=chat_message,
        defaults={"project": project, "comment": comment, "escalated": escalate, "snapshot": snapshot},
    )
    record_audit(user, "ai_report.saved", found, kind=kind, target=str(target.pk), escalated=escalate, new=created)
    return found


@transaction.atomic
def review(staff, found, status=None, staff_note=None):
    if status is not None:
        found.status = status
    if staff_note is not None:
        found.staff_note = staff_note
    found.reviewed_by, found.reviewed_at = staff, timezone.now()
    found.save()
    record_audit(staff, "ai_report.reviewed", found, company=found.company, status=found.status)
    return found
