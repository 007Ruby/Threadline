"""Development only: add a practice project to your own account, connected to your own email address.

It also adds a colleague, Noor Khalil, with her own account and mailbox, so the privacy rules between two people can
be tried. The practice seed guide describes everything it creates.
"""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from drafting.models import Draft, Publication
from core import practice_clinic, practice_data as practice, practice_paths
from core.background import finish
from core.practice_demo import deliver
from core.practice_tracking import seed as seed_tracking
from core.scenario import Scenario, ScenarioError, load_contract
from projects.models import MailboxConnection, Project, ProjectMembership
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

        parser.add_argument(
            "--every-step", action="store_true",
            help="Also add a second practice project with one record at every step, such as each point of a dispute.",
        )

    def handle(self, username, email=None, reset=False, emails="none", every_step=False, **options):
        if not settings.DEBUG:
            raise CommandError("seed_practice only runs with DJANGO_DEBUG=true, so invented records never reach real accounts.")
        email = (email or settings.IMAP_USERNAME).strip().lower()
        if not email:
            raise CommandError("Give --email, or set IMAP_USERNAME in backend/.env.")
        user = User.objects.filter(username__iexact=username).first()
        if user is None:
            raise CommandError(f"No account called {username}. Create one on the sign-in page first.")
        existing = Project.objects.filter(owner=user, name__in=[practice.PROJECT["name"], practice_clinic.PROJECT["name"]])
        if existing.exists() and not reset:
            self.stdout.write(f"{user.username} already has the practice project. Add --reset to start it again, with --every-step to add the second one.")
            return
        try:
            delivered = self.seed(user, email, existing if reset else None, emails, every_step)
        except ScenarioError as error:
            raise CommandError(str(error)) from error
        finish()
        self.stdout.write(f"Added \"{practice.PROJECT['name']}\" to {user.username}, connected to {email}.")
        if every_step:
            self.stdout.write(f"Added \"{practice_clinic.PROJECT['name']}\" too. Switch to it with Project, at the top left.")
        colleague = practice.COLLEAGUE
        self.stdout.write(
            f"Your colleague {colleague['display_name']} is a member. Sign in as {colleague['username']} "
            f"with password {colleague['password']} to see her view."
        )
        if delivered:
            where = "filed into their events" if emails == "filed" else "waiting in the inbox"
            self.stdout.write(f"Delivered {delivered} practice emails, {where}.")

    @transaction.atomic
    def seed(self, user, email, old, emails, every_step):
        if old is not None:
            # Only this account's practice projects, and only in development (checked above). Emails before the
            # project, as each email holds on to the project's mailbox.
            # Published versions are protected from deletion in the app, so they go first, then the drafts.
            Publication.objects.filter(project__in=old).delete()
            Draft.objects.filter(project__in=old).delete()
            Item.objects.filter(project__in=old).delete()
            old.delete()
        project = create_project(user, **practice.PROJECT)
        # Connected now, so sync_mail only imports emails from this moment on.
        mailbox = MailboxConnection.objects.create(project=project, user=user, address=email, connected_at=timezone.now())
        noor = self.colleague(user)
        ProjectMembership.objects.create(project=project, user=noor, role=ProjectMembership.Role.MEMBER)
        # Her mailbox isn't connected to a real inbox; her emails come only from this seed.
        theirs = MailboxConnection.objects.create(
            project=project, user=noor, address=practice.COLLEAGUE["address"], connected_at=timezone.now(),
            status=MailboxConnection.Status.DISCONNECTED,
        )
        load_contract(user, project, practice.PART_PRIORITY)
        if not user.company.email_domains:
            # So drafts label BuildCo's own emails "Internal". Settings shows it, and an administrator can change it.
            user.company.email_domains = [practice.COMPANY_DOMAIN]
            user.company.save(update_fields=["email_domains"])
        scenario = Scenario(
            practice, user, project, mailbox, timezone.now().date(), id_prefix=f"practice-{project.pk}", mailboxes={"noor": theirs},
        )
        scenario.load()
        # Contract dates, issues, payments and one card of every kind, so each can be tried by hand.
        seed_tracking(user, project, scenario.events, noor)
        practice_paths.seed_first(user, project, mailbox)
        if every_step:
            practice_clinic.seed(user, noor)
        return deliver(user, project, mailbox, scenario.events, emails, colleague=theirs) if emails != "none" else 0

    def colleague(self, user):
        """Noor's account, made in your company the first time. An existing account keeps its password."""
        details = practice.COLLEAGUE
        found = User.objects.filter(username__iexact=details["username"]).first()
        if found is None:
            found = User.objects.create_user(
                details["username"], user.company, password=details["password"], display_name=details["display_name"],
            )
        return found
