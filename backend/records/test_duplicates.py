"""Duplicates: exact copies by Message-ID and sender, forwarded copies by subject and text, and never a hidden match."""
import pytest
from django.utils import timezone

from conftest import api_client
from projects.models import MailboxConnection, ProjectMembership
from records import duplicates, services
from records.duplicates import find_duplicate
from records.intake import receive_email
from records.models import DuplicateCheck

pytestmark = pytest.mark.django_db
E3 = b"From: Layla Nasser <l.nasser@engineer.example>\nTo: ruby@buildco.example\nCc: noor@buildco.example\nSubject: IPC 7 deductions\nMessage-ID: <e3@engineer.example>\n\nAED 320,000 released on delivery notes."
E8 = b"From: Hamad <site@buildco.example>\nSubject: Level 12 transfer slab - still no drawings\nMessage-ID: <e8@buildco.example>\nDate: Mon, 14 Dec 2026 08:00:00 +0400\n\nWe still haven't received the IFC reinforcement drawings for the Level 12 transfer slab.\nFormwork is up."
N3 = b"From: Hamad <site@buildco.example>\nSubject: FW: Level 12 transfer slab - still no drawings\nMessage-ID: <n3@buildco.example>\nDate: Mon, 14 Dec 2026 09:00:00 +0400\n\nNoor, FYI for costing.\n\n---------- Forwarded message ----------\n> We still haven't received the IFC reinforcement drawings\n> for the Level 12 transfer slab.\n> Formwork is up."


class Answer:
    def __init__(self, copy):
        self.copy, self.calls = copy, 0

    def complete(self, instructions, input):
        self.calls += 1
        return '{"copy": %s}' % ("true" if self.copy else "false")


@pytest.fixture
def boxes(project, user, colleague):
    ProjectMembership.objects.create(project=project, user=colleague, role="member")
    ruby = MailboxConnection.objects.create(project=project, user=user, address="ruby@buildco.example", connected_at=timezone.now())
    noor = MailboxConnection.objects.create(project=project, user=colleague, address="noor@buildco.example", connected_at=timezone.now())
    return ruby, noor


@pytest.fixture
def event(project, user):
    return services.create_event(user, project, title="IPC 7 certified short")


def test_a_copy_is_matched_only_once_the_original_is_visible(boxes, user, colleague, event):
    ruby_box, noor_box = boxes
    original, _ = receive_email(ruby_box, E3)
    copy, _ = receive_email(noor_box, E3)
    # Ruby's copy is unfiled, so it's private to her: Noor gets no warning and no hint it exists.
    assert find_duplicate(copy, colleague) is None
    services.file_item(user, original, [event])
    found = find_duplicate(copy, colleague)
    assert found["item_id"] == str(original.pk) and found["how"] == "exact"
    assert found["owner"] == (user.display_name or user.username) and found["events"][0]["title"] == "IPC 7 certified short"
    # Kept private, it disappears again.
    services.set_private(user, original, True)
    assert find_duplicate(copy, colleague) is None


def test_a_forged_message_id_from_another_sender_is_not_a_copy(boxes, user, colleague, event):
    ruby_box, noor_box = boxes
    original, _ = receive_email(ruby_box, E3)
    services.file_item(user, original, [event])
    forged, _ = receive_email(noor_box, E3.replace(b"Layla Nasser <l.nasser@engineer.example>", b"Layla <layla@engineer-portal.example>"))
    assert find_duplicate(forged, colleague) is None


def test_a_forward_is_matched_by_subject_and_its_quoted_text_without_the_ai(boxes, user, colleague, event):
    ruby_box, noor_box = boxes
    original, _ = receive_email(ruby_box, E8)
    services.file_item(user, original, [event])
    forward, _ = receive_email(noor_box, N3)
    provider = Answer(False)
    found = find_duplicate(forward, colleague, provider)
    assert found["item_id"] == str(original.pk) and found["how"] == "forwarded" and provider.calls == 0


def test_the_ai_decides_unclear_forwards_once(boxes, user, colleague, event):
    ruby_box, noor_box = boxes
    original, _ = receive_email(ruby_box, E8)
    services.file_item(user, original, [event])
    retyped, _ = receive_email(noor_box, N3.replace(b"> We still haven't received the IFC reinforcement drawings\n> for", b"> Drawings missing for"))
    provider = Answer(True)
    assert find_duplicate(retyped, colleague, provider)["how"] == "forwarded"
    assert find_duplicate(retyped, colleague, provider) is not None and provider.calls == 1
    assert DuplicateCheck.objects.get().is_copy is True


def test_a_forward_never_matches_a_hidden_original(boxes, user, colleague, event):
    ruby_box, noor_box = boxes
    original, _ = receive_email(ruby_box, E8)
    services.file_item(user, original, [event], private=True)
    forward, _ = receive_email(noor_box, N3)
    provider = Answer(True)
    assert find_duplicate(forward, colleague, provider) is None and provider.calls == 0


def test_the_inbox_shows_the_warning_and_not_needed_sets_the_copy_aside(boxes, project, user, colleague, event):
    ruby_box, noor_box = boxes
    original, _ = receive_email(ruby_box, E3)
    services.file_item(user, original, [event])
    copy, _ = receive_email(noor_box, E3)
    noor = api_client(colleague)
    base = f"/api/projects/{project.pk}/items"
    listed = noor.get(f"{base}/").json()[0]
    assert listed["duplicate"]["item_id"] == str(original.pk)
    done = noor.post(f"{base}/{copy.pk}/duplicate/", {"of": str(original.pk)}, format="json").json()
    assert done["tab"] == "not_relevant" and done["duplicate_of"]["title"] == "IPC 7 deductions" and done["duplicate"] is None
    # Moving it back clears the mark.
    assert noor.post(f"{base}/{copy.pk}/relevant/", {}, format="json").json()["duplicate_of"] is None


def test_not_needed_needs_an_original_the_owner_can_see(boxes, project, user, colleague):
    ruby_box, noor_box = boxes
    hidden, _ = receive_email(ruby_box, E3)
    copy, _ = receive_email(noor_box, E3)
    noor = api_client(colleague)
    url = f"/api/projects/{project.pk}/items/{copy.pk}/duplicate/"
    assert noor.post(url, {"of": str(hidden.pk)}, format="json").status_code == 404
    assert noor.post(url, {"of": "nope"}, format="json").status_code == 400
