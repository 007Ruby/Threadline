from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import Company, User
from core import demo_data as demo
from core.practice_tracking import contract_dates
from core.scenario import Scenario, ScenarioError, load_contract
from projects.models import MailboxConnection
from projects.services import create_project


class Command(BaseCommand):
    help = "Create a demo account and project with events, emails and the sample contract."

    def add_arguments(self, parser):
        parser.add_argument("--allow-without-debug", action="store_true", help="Run even when DJANGO_DEBUG is off.")

    def handle(self, allow_without_debug=False, **options):
        # A known password must never be created on a real server by accident.
        if not settings.DEBUG and not allow_without_debug:
            raise CommandError("seed_demo only runs with DJANGO_DEBUG=true.")
        if User.objects.filter(username=demo.USERNAME).exists():
            self.stdout.write(f"The demo account already exists. Sign in as {demo.USERNAME}.")
            return
        try:
            self.seed(timezone.now().date())
        except ScenarioError as error:
            raise CommandError(str(error)) from error
        self.stdout.write(f"Created the demo project. Sign in as {demo.USERNAME} with password {demo.PASSWORD}.")

    @transaction.atomic
    def seed(self, today):
        company = Company.objects.create(name=demo.COMPANY)
        user = User.objects.create_user(
            demo.USERNAME, company, password=demo.PASSWORD, role=User.Role.ADMIN, display_name="Demo contracts manager"
        )
        project = create_project(user, **demo.PROJECT)
        mailbox = MailboxConnection.objects.create(
            project=project, user=user, status=MailboxConnection.Status.DISCONNECTED, connected_at=timezone.now(),
            address=demo.MAILBOX_ADDRESS,
        )
        load_contract(user, project, demo.PART_PRIORITY)
        contract_dates(user, project)
        Scenario(demo, user, project, mailbox, today, id_prefix="demo").load()
