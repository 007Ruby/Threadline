"""Turn a raw email into an inbox item. Every route in, real or for testing, goes through receive_email."""
import logging

from django.db import IntegrityError, models, transaction

from audit.services import record_audit
from records.email_parsing import parse_email
from core.background import run_after_commit
from records.models import EmailDetail, Item
from records.project_placement import choose_with_ai, place
from records.references import refresh_references

logger = logging.getLogger(__name__)


def _parent(mailbox, project, message_ids):
    """The email this one replies to, if its owner can see it: their own, or one a colleague shared."""
    from records.visibility import visible_items

    if not message_ids:
        return None
    seen = visible_items(mailbox.user, project).values("pk")
    details = EmailDetail.objects.filter(item__in=seen, internet_message_id__in=message_ids).select_related("item")
    # A copy in the owner's own mailbox comes first, so a reply threads with what they can act on.
    found = {}
    for detail in sorted(details, key=lambda d: d.item.owner_id != mailbox.user_id):
        found.setdefault(detail.internet_message_id, detail.item)
    return next((found[message_id] for message_id in message_ids if message_id in found), None)


def receive_email(mailbox, raw, graph_message_id=None, project=None):
    """Store one email. Returns (item, created). Receiving the same email again changes nothing.

    Every route hands over the email's original form (MIME): forwarding, IMAP, and later Outlook, whose Graph API
    gives each message's MIME. Outlook also passes its own message id. Duplicates are found by the email's
    Message-ID header, so the same email arriving by two routes is still kept once.
    project is given only when it's already known, as for practice emails. Otherwise it's worked out.
    """
    parsed = parse_email(raw)
    graph_id = graph_message_id or parsed.message_id  # Without Outlook, the header doubles as the stored id.
    same = models.Q(graph_message_id=graph_id)
    if parsed.message_id:
        same |= models.Q(internet_message_id=parsed.message_id)
    # One copy per person: an older second forwarding address of theirs doesn't add the email twice.
    existing = EmailDetail.objects.filter(same, mailbox__user=mailbox.user).first()
    if existing:
        return existing.item, False
    project, sure = (project, True) if project else place(mailbox, parsed.subject, parsed.body, parsed.replies_to)
    sent = bool(mailbox.address) and parsed.sender_address == mailbox.address.lower()
    try:
        with transaction.atomic():
            item = Item.objects.create(
                project=project, owner=mailbox.user, type=Item.Type.EMAIL, title=parsed.subject, body=parsed.body,
                occurred_at=parsed.sent_at, responds_to=_parent(mailbox, project, parsed.replies_to), project_unsure=not sure,
            )
            EmailDetail.objects.create(
                item=item, mailbox=mailbox, graph_message_id=graph_id, internet_message_id=parsed.message_id,
                direction=EmailDetail.Direction.SENT if sent else EmailDetail.Direction.RECEIVED,
                from_to_cc={"from": parsed.sender, "to": parsed.to, "cc": parsed.cc, "attachments": parsed.attachments},
            )
            record_audit(None, "email.received", item, company=project.company, message_id=parsed.message_id)
    except IntegrityError:
        # The same email arrived twice at once. The unique constraint kept one copy.
        return EmailDetail.objects.filter(same, mailbox__user=mailbox.user).first().item, False
    _keep_attachments(item, parsed.attachment_files)
    refresh_references(item)
    if project.deleted_at:
        pass  # Their only project was deleted. The email is kept there in case it's restored, and no AI reads it.
    elif sure:
        _suggest(item)
    else:
        # Event suggestions wait until the email has a project.
        run_after_commit(choose_with_ai, item.pk)
    return item, True


def _keep_attachments(item, files):
    """Kept after the email is saved, so a file that can't be read or stored never loses the email itself."""
    from records.attachments import store_attachments

    try:
        store_attachments(item, files)
    except Exception:
        logger.exception("Couldn't keep the attachments of item %s", item.pk)


def _suggest(item):
    """The email is already saved, so a failed suggestion only leaves it undecided in Action required."""
    from records.triage import suggest_placement

    try:
        # Something you sent is never set aside as noise by the AI. You decide that yourself.
        suggest_placement(item, relevant_only=item.email.direction == EmailDetail.Direction.SENT)
    except Exception:
        logger.exception("Couldn't suggest an event for item %s", item.pk)
