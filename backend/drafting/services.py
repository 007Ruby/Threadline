"""Everything a person does to a draft. Each change is saved with an audit entry; slow AI work runs afterwards."""
import uuid
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from audit.services import record_audit
from core.background import run_after_commit
from drafting.models import Draft, DraftComment
from drafting.writer import write_version
from records import services as record_services
from records.attachments import store_attachments
from records.models import Item


STALLED_AFTER = timedelta(minutes=3)  # A draft takes under a minute; this long means the work was lost.
STALLED_MESSAGE = "The AI took too long and was stopped. Your previous version and comments are kept. Try again."


class NotReady(ValueError):
    """The draft is still being written, or nothing has changed since its last version."""


class Locked(NotReady):
    """The AI is writing, so nothing on the draft can change until it finishes or fails."""

    def __init__(self):
        super().__init__("The AI is writing. Try again when it's finished.")


def _start_writing(draft):
    """Lock the draft and start a run. The writer saves its version only if this run is still the current one."""
    draft.status, draft.error = Draft.Status.WRITING, ""
    draft.writing_run, draft.writing_since = uuid.uuid4(), timezone.now()
    draft.save(update_fields=["status", "error", "writing_run", "writing_since", "updated_at"])
    run_after_commit(write_version, str(draft.pk), str(draft.writing_run))


def unlock_if_stalled(draft):
    """A run that never finished (the server restarted, say) is given up on, so the draft unlocks."""
    if draft.locked and draft.writing_since and timezone.now() - draft.writing_since > STALLED_AFTER:
        updated = Draft.objects.filter(pk=draft.pk, writing_run=draft.writing_run, status=Draft.Status.WRITING).update(
            status=Draft.Status.FAILED, error=STALLED_MESSAGE, writing_run=None,
        )
        if updated:
            draft.status, draft.error, draft.writing_run = Draft.Status.FAILED, STALLED_MESSAGE, None
    return draft


def ensure_unlocked(draft):
    draft.refresh_from_db(fields=["status", "error", "writing_run", "writing_since"])  # The database decides, not a stale copy.
    if unlock_if_stalled(draft).locked:
        raise Locked()


@transaction.atomic
def _claim_stage(event):
    """Which claim the event's notice issue is at: interim while the effects continue, final once they end."""
    from tracking.issues import stage
    from tracking.models import Issue

    issue = Issue.objects.filter(event=event, kind=Issue.Kind.NOTICE, outcome="").first() if event else None
    current = stage(issue) if issue else ""
    return {"interim": "interim", "final_claim": "final"}.get(current, "detailed")


def _followed(event):
    """The documents whose replies and dates are followed here. A price is followed by the variation's own steps."""
    if event.is_payment:
        return (Draft.Kind.SUSPENSION, Draft.Kind.TERMINATION)
    if event.is_variation:
        return (Draft.Kind.RFI,)
    return (Draft.Kind.NOTICE, Draft.Kind.CLAIM, Draft.Kind.RFI)


def start_draft(author, kind, event=None, item=None, required_items=(), reason=""):
    """Create a draft and have the AI write it straight away. The page shows progress until it's ready."""
    draft = Draft.objects.create(
        project=(event or item).project, kind=kind, event=event, item=item, author=author, required_items=list(required_items),
        claim_stage=_claim_stage(event) if kind == Draft.Kind.CLAIM else "",
        notice_reason=reason if kind in (Draft.Kind.SUSPENSION, Draft.Kind.TERMINATION) else "",
    )
    record_audit(author, "draft.started", draft, kind=kind, required=[str(pk) for pk in required_items])
    follows = event is not None and kind in _followed(event)
    if follows:
        # Writing the document starts its issue, so the steps and due dates show on the event.
        from tracking.issues import start as start_issue

        issue = start_issue(author, event, {"rfi": "question", "claim": "notice"}.get(kind, kind))
        if reason and not issue.reason:
            issue.reason = reason
            issue.save(update_fields=["reason", "updated_at"])
    _start_writing(draft)
    return draft


def changes_since_last_version(draft):
    """What the next redraft would act on: facts rejected or restored, and comments or files added or removed."""
    version = draft.current()
    if version is None:
        return False
    rejected = set(draft.facts.filter(rejected=True).values_list("key", flat=True))
    comments = {str(pk) for pk in draft.comments.values_list("pk", flat=True)}
    return rejected != set(version.rejected_facts) or comments != set(version.comments_used)


@transaction.atomic
def set_rejected(actor, fact, rejected):
    ensure_unlocked(fact.draft)
    fact.rejected = rejected
    fact.save(update_fields=["rejected", "updated_at"])
    record_audit(actor, "draft.fact_rejected" if rejected else "draft.fact_restored", fact.draft, fact=fact.key)
    return fact


@transaction.atomic
def add_comment(actor, draft, text):
    ensure_unlocked(draft)
    comment = DraftComment.objects.create(draft=draft, text=text.strip())
    record_audit(actor, "draft.comment_added", draft)
    return comment


@transaction.atomic
def add_upload(actor, draft, upload, keep_private=False):
    """Save a file for the draft to use.

    On an event, or a shared filed email, it becomes a record on the event, shared unless kept private, so drafts can
    cite it and exports include it. On an unfiled or private email it's attached to that email, so only its owner
    sees it.
    """
    ensure_unlocked(draft)
    content = upload.read()
    files = [(upload.name, upload.content_type or "application/octet-stream", content)]
    if draft.event:
        events = [draft.event]
    else:
        links = draft.item.event_links.filter(unlinked_at__isnull=True, event__binned_at__isnull=True).select_related("event")
        events = [link.event for link in links] if not draft.item.private else []
    if events:
        record = Item.objects.create(
            project=draft.project, type=Item.Type.MANUAL, title=upload.name[:500], body="",
            occurred_at=timezone.now(), created_by=actor, owner=actor,
        )
        store_attachments(record, files)
        record_services.file_item(actor, record, events, private=keep_private)
        comment = DraftComment.objects.create(draft=draft, upload_item=record, upload_name=upload.name[:500])
    else:
        attachment = store_attachments(draft.item, files)[0]
        comment = DraftComment.objects.create(draft=draft, upload_attachment=attachment, upload_name=upload.name[:500])
    record_audit(actor, "draft.file_added", draft, name=upload.name[:200])
    return comment


@transaction.atomic
def remove_comment(actor, comment):
    """Undo a comment or file the draft hasn't used yet. A removed file's record is deleted with it."""
    draft = comment.draft
    ensure_unlocked(draft)
    version = draft.current()
    if version and str(comment.pk) in version.comments_used:
        raise NotReady("This was already used in a version, so it stays with the draft's history.")
    if comment.upload_item_id:
        comment.upload_item.delete()
    if comment.upload_attachment_id:
        comment.upload_attachment.file.delete(save=False)
        comment.upload_attachment.delete()
    comment.delete()
    record_audit(actor, "draft.comment_removed", draft)


@transaction.atomic
def redraft(actor, draft):
    ensure_unlocked(draft)
    if not changes_since_last_version(draft) and draft.status != Draft.Status.FAILED:
        raise NotReady("Reject a fact, or add a comment or file, before redrafting.")
    record_audit(actor, "draft.redraft_requested", draft)
    _start_writing(draft)
    return draft


@transaction.atomic
def add_sent_version(actor, publication, upload):
    """Keep the document as it was finally sent, as a shared record on the events the publication belongs to."""
    draft = publication.draft
    if draft.event:
        events = [draft.event]
    else:
        links = draft.item.event_links.filter(unlinked_at__isnull=True, event__binned_at__isnull=True).select_related("event")
        events = [link.event for link in links]
    if not events:
        raise NotReady("File the email under an event first, so the sent version has somewhere to go.")
    record = Item.objects.create(
        project=draft.project, type=Item.Type.MANUAL, title=f"Sent version: {publication.title}"[:500], body="",
        occurred_at=timezone.now(), created_by=actor, owner=actor,
    )
    store_attachments(record, [(upload.name, upload.content_type or "application/octet-stream", upload.read())])
    record_services.file_item(actor, record, events, private=False)
    publication.sent_item = record
    publication.save(update_fields=["sent_item", "updated_at"])
    record_audit(actor, "draft.sent_version_added", draft, publication=publication.number, name=upload.name[:200])
    return record
