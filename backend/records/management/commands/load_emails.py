"""Development only: feed a folder of .eml files into a project's inbox, exactly as forwarding would."""
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from core import demo_data
from projects.models import MailboxConnection, Project
from records.intake import receive_email


class Command(BaseCommand):
    help = "Load every .eml file in a folder into a project's inbox. Only runs with DJANGO_DEBUG=true."

    def add_arguments(self, parser):
        parser.add_argument("folder")
        target = parser.add_mutually_exclusive_group(required=True)
        target.add_argument("--project", help="The project's ID.")
        target.add_argument("--demo", action="store_true", help="Use the demo project from seed_demo.")

    def handle(self, folder, project=None, demo=False, **options):
        if not settings.DEBUG:
            raise CommandError("load_emails only runs with DJANGO_DEBUG=true, so test emails never reach real projects.")
        files = sorted(Path(folder).glob("*.eml"))
        if not files:
            raise CommandError(f"No .eml files found in {folder}.")
        target = self.find_project(project, demo)
        for path in files:
            item, created = receive_email(self.mailbox(target), path.read_bytes(), project=target)
            self.stdout.write(self.describe(path, item, created))

    def find_project(self, project_id, demo):
        if demo:
            found = Project.objects.filter(name=demo_data.PROJECT["name"], owner__username=demo_data.USERNAME).first()
            if found is None:
                raise CommandError("Run seed_demo first.")
            return found
        found = Project.objects.filter(pk=project_id).first()
        if found is None:
            raise CommandError(f"No project with ID {project_id}.")
        return found

    def mailbox(self, project):
        # The emails go to the project owner's own mailbox.
        mailbox, _ = MailboxConnection.objects.get_or_create(
            project=project, user=project.owner, defaults={"connected_at": timezone.now()}
        )
        return mailbox

    def describe(self, path, item, created):
        if not created:
            return f"{path.name}: already loaded"
        suggestion = item.suggestions.order_by("-created_at").first()
        if suggestion is None:
            return f"{path.name}: added, no suggestion"
        if suggestion.type == "not_relevant":
            return f"{path.name}: added, filed as not relevant"
        if suggestion.type == "existing_event":
            return f"{path.name}: added, suggested event: {suggestion.event.title}"
        return f"{path.name}: added, suggested new event: {suggestion.payload.get('title', '')}"
