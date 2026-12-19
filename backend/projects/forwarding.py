"""Email forwarding: each member's mailbox gets its own secret URL that an inbound email service posts emails to."""
import hashlib
import secrets

from django.db import transaction
from django.utils import timezone

from audit.services import record_audit
from projects.models import MailboxConnection


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


@transaction.atomic
def issue_forwarding_token(actor, project, address):
    """Create a new secret for the actor's own mailbox in the project. Any earlier secret stops working."""
    token = secrets.token_urlsafe(32)
    mailbox, _ = MailboxConnection.objects.get_or_create(project=project, user=actor, defaults={"connected_at": timezone.now()})
    mailbox.address = address
    mailbox.inbound_token_hash = _hash(token)
    mailbox.status = MailboxConnection.Status.ACTIVE
    mailbox.save()
    record_audit(actor, "mailbox.forwarding_set", mailbox, address=address)
    return token


@transaction.atomic
def stop_forwarding(actor, project):
    mailbox = MailboxConnection.objects.filter(project=project, user=actor).first()
    if mailbox:
        mailbox.inbound_token_hash = None
        mailbox.status = MailboxConnection.Status.DISCONNECTED
        mailbox.save()
        record_audit(actor, "mailbox.forwarding_stopped", mailbox)


def find_mailbox(token):
    if not token:
        return None
    return MailboxConnection.objects.filter(inbound_token_hash=_hash(token)).select_related("project").first()
