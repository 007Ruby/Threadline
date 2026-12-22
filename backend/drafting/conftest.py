import json
from types import SimpleNamespace

import pytest
from django.utils import timezone

from projects.models import MailboxConnection, ProjectMembership
from records import services
from records.intake import receive_email


class Script:
    """Answers each AI call with the next reply, and keeps every prompt it was given."""

    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def complete(self, instructions, input):
        self.prompts.append(instructions + "\n" + input)
        reply = self.replies.pop(0) if self.replies else {}
        return reply if isinstance(reply, str) else json.dumps(reply(input) if callable(reply) else reply)

    def embed(self, texts):
        return [[0.0] * 1536 for _ in texts]


@pytest.fixture
def script(monkeypatch):
    """Install a scripted AI for the writer, with no contract passages unless a test adds some."""
    from drafting import sources, writer

    holder = SimpleNamespace(provider=Script(), passages=[])
    monkeypatch.setattr(writer, "get_provider", lambda: holder.provider)
    monkeypatch.setattr(sources, "contract_strategy", lambda provider: SimpleNamespace(passages=lambda p, q: holder.passages))
    return holder


@pytest.fixture
def site(project, user, colleague):
    """Ruby's event with a shared external email, a shared internal email, and Noor as a member."""
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    ProjectMembership.objects.create(project=project, user=colleague, role="member")
    project.company.email_domains = ["buildco.example"]
    project.company.save()
    box = MailboxConnection.objects.create(project=project, user=user, address="ruby@buildco.example", connected_at=timezone.now())
    event = services.create_event(user, project, title="Crane breakdown", description="TC-1 out of service.")
    external, _ = receive_email(box, b"From: CraneServ <ops@craneserv.example>\nTo: ruby@buildco.example\nSubject: TC-1 gearbox\nMessage-ID: <c1@x>\nDate: Mon, 14 Dec 2026 08:00:00 +0400\n\nThe slewing gearbox failed on 9 December. Back in service in 9 to 10 days.")
    internal, _ = receive_email(box, b"From: Hamad <site@buildco.example>\nTo: ruby@buildco.example\nSubject: TC-1 standby\nMessage-ID: <c2@x>\nDate: Mon, 14 Dec 2026 09:00:00 +0400\n\nTwo lifting crews were on standby for 3 days.")
    for item in (external, internal):
        services.file_item(user, item, [event])
    return SimpleNamespace(event=event, external=external, internal=internal, box=box)
