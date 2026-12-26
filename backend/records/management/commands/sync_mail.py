"""Keep a project's inbox in step with a Gmail account, using the IMAP settings in backend/.env."""
import imaplib
import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from core.background import finish
from projects.models import MailboxConnection
from records.mail_sync import MailSyncError, connect, sync_mailbox


class Command(BaseCommand):
    help = "Import new emails from the IMAP mailbox in backend/.env into the project with the same email address."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Check once and stop.")
        parser.add_argument("--every", type=int, default=60, help="Seconds between checks. Default 60.")

    def handle(self, once=False, every=60, **options):
        username, password = settings.IMAP_USERNAME, settings.IMAP_PASSWORD
        if not username or not password:
            raise CommandError("Set IMAP_USERNAME and IMAP_PASSWORD in backend/.env, then restart this command.")
        mailboxes = list(MailboxConnection.objects.filter(
            address__iexact=username, status=MailboxConnection.Status.ACTIVE
        ).select_related("project"))
        if not mailboxes:
            raise CommandError(
                f"No project uses {username} as its email address. Run seed_practice --email {username}, "
                "or enter it under Settings → Email forwarding."
            )
        names = ", ".join(m.project.name for m in mailboxes)
        self.stdout.write(f"Reading {username} into: {names}. Press Ctrl+C to stop.")
        while True:
            self.check_mailboxes(username, password, mailboxes)
            if once:
                finish()  # The AI may still be choosing projects.
                return
            time.sleep(max(every, 10))

    # Not called check(): Django's own check() runs before every command from the terminal.
    def check_mailboxes(self, username, password, mailboxes):
        try:
            client = connect(settings.IMAP_HOST, username, password)
        except MailSyncError as error:
            raise CommandError(str(error)) from error
        try:
            for mailbox in mailboxes:
                mailbox.refresh_from_db()
                for result in sync_mailbox(client, mailbox, settings.IMAP_ONLY_ADDRESSES):
                    self.stdout.write(f"{result.folder}: {result.outcome}: {result.subject or result.uid}")
        except (imaplib.IMAP4.abort, OSError) as error:
            # A dropped connection is retried on the next check.
            self.stderr.write(f"Lost the connection, trying again shortly: {error}")
        finally:
            try:
                client.logout()
            except (imaplib.IMAP4.error, OSError):
                pass
