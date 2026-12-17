"""Development only: add a practice project to your own account, connected to your own email address."""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from core import practice_data as practice
from core.practice_demo import deliver
from core.scenario import Scenario, ScenarioError, load_contract
from projects.models import MailboxConnection, Project
from projects.services import create_project
from records.models import Item


class Command(BaseCommand):
    help = "Add the practice project to an account, using your email address for sync_mail. Needs DJANGO_DEBUG=true."

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True, help="The account to add the project to.")
        parser.add_argument("--email", help="The project's email address. Defaults to IMAP_USERNAME in backend/.env.")
        parser.add_argument("--reset", action="store_true", help="Delete your existing practice project and start again.")
        parser.add_argument(
            "--emails", choices=["none", "waiting", "filed"], default="none",
            help="Deliver the practice guide's emails as if emailed: waiting in the inbox, or filed into their events.",
        )

    def handle(self, username, email=None, reset=False, emails="none", **options):
        if not settings.DEBUG:
            raise CommandError("seed_practice only runs with DJANGO_DEBUG=true, so invented records never reach real accounts.")
        email = (email or settings.IMAP_USERNAME).strip().lower()
        if not email:
            raise CommandError("Give --email, or set IMAP_USERNAME in backend/.env.")
        user = User.objects.filter(username__iexact=username).first()
        if user is None:
            raise CommandError(f"No account called {username}. Create one on the sign-in page first.")
        existing = Project.objects.filter(owner=user, name=practice.PROJECT["name"])
        if existing.exists() and not reset:
            self.stdout.write(f"{user.username} already has the practice project. Add --reset to start it again.")
            return
        try:
            delivered = self.seed(user, email, existing if reset else None, emails)
        except ScenarioError as error:
            raise CommandError(str(error)) from error
        self.stdout.write(f"Added \"{practice.PROJECT['name']}\" to {user.username}, connected to {email}.")
        if delivered:
            where = "filed into their events" if emails == "filed" else "waiting in the inbox"
            self.stdout.write(f"Delivered {delivered} practice emails, {where}.")

    @transaction.atomic
    def seed(self, user, email, old, emails):
        if old is not None:
            # Only this account's practice project, and only in development (checked above). Emails first, as each
            # email holds on to the project's mailbox.
            Item.objects.filter(project__in=old).delete()
            old.delete()
        project = create_project(user, **practice.PROJECT)
        # Connected now, so sync_mail only imports emails from this moment on.
        mailbox = MailboxConnection.objects.create(project=project, user=user, address=email, connected_at=timezone.now())
        load_contract(user, project, practice.PART_PRIORITY)
        scenario = Scenario(practice, user, project, mailbox, timezone.now().date(), id_prefix=f"practice-{project.pk}")
        scenario.load()
        return deliver(user, project, mailbox, scenario.events, emails) if emails != "none" else 0
