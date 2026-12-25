"""Email forwarding: each member's mailbox gets its own secret URL that an inbound email service posts emails to."""
import hashlib
import secrets

from django.db import transaction
from django.utils import timezone

from audit.services import record_audit
from projects.models import MailboxConnection


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def personal_mailbox(user):
    """The one mailbox a person connects. Emails reaching it are sorted into their projects.

    People who connected a mailbox in several projects before keep every forwarding address working; the one set up
    most recently counts as theirs.
    """
    mailboxes = MailboxConnection.objects.filter(user=user).select_related("project")
    return mailboxes.filter(inbound_token_hash__isnull=False).order_by("-updated_at").first() or mailboxes.order_by("-updated_at").first()


@transaction.atomic
def issue_forwarding_token(actor, project, address):
    """Create a new secret for the actor's own mailbox. Any earlier secret for it stops working.

    The first time, the mailbox is kept in this project; after that the same mailbox is used from every project.
    """
    token = secrets.token_urlsafe(32)
    mailbox = personal_mailbox(actor)
    if mailbox is None:
        mailbox = MailboxConnection.objects.create(project=project, user=actor, connected_at=timezone.now())
    mailbox.address = address
    mailbox.inbound_token_hash = _hash(token)
    mailbox.status = MailboxConnection.Status.ACTIVE
    mailbox.save()
    record_audit(actor, "mailbox.forwarding_set", mailbox, address=address)
    return token


@transaction.atomic
def stop_forwarding(actor, project):
    """Turn off the person's mailbox, and any older forwarding address of theirs, from whichever project."""
    for mailbox in MailboxConnection.objects.filter(user=actor, inbound_token_hash__isnull=False):
        mailbox.inbound_token_hash = None
        mailbox.status = MailboxConnection.Status.DISCONNECTED
        mailbox.save()
        record_audit(actor, "mailbox.forwarding_stopped", mailbox)


def find_mailbox(token):
    if not token:
        return None
    return MailboxConnection.objects.filter(inbound_token_hash=_hash(token)).select_related("project").first()
