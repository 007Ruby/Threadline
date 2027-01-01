"""Run once a day (see SETUP.md): adds code-only suggestions such as late replies, for every project."""
from django.core.management.base import BaseCommand

from projects.models import Project
from tracking.checks import run_checks


class Command(BaseCommand):
    help = "Check every project for overdue replies and other steps worked out by code."

    def handle(self, *args, **options):
        for project in Project.objects.live():
            run_checks(project)
        self.stdout.write("Daily check done.")
