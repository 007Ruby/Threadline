"""One mailbox per person, sorted into their projects."""
import json

import pytest
from django.utils import timezone

from audit.models import AuditLog
from conftest import api_client
from core.ai import FakeProvider
from projects.forwarding import issue_forwarding_token, personal_mailbox
from projects.models import MailboxConnection, Project, ProjectMembership
from records import project_placement, services
from records.intake import receive_email
from records.models import AISuggestion, Event, Item, ItemEventLink


class Scripted(FakeProvider):
    def __init__(self, project, **more):
        self.reply = {"project": project, **more}

    def complete(self, instructions, input):
        self.prompt = input
        return json.dumps(self.reply)


@pytest.fixture
def second(user):
    project = Project.objects.create(owner=user, name="Reem Gardens")
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    return project


@pytest.fixture
def first(project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    return project


@pytest.fixture
def mailbox(first, user):
    return MailboxConnection.objects.create(project=first, user=user, address="ruby@gulf.test", connected_at=timezone.now())


@pytest.fixture
def colleague_api(first, second, colleague):
    for project in (first, second):
        ProjectMembership.objects.create(project=project, user=colleague, role="member")
    return api_client(colleague)


def email(message_id, subject="Crane TC-1", reply_to=""):
    headers = f"From: Omar <o@engineer.example>\nTo: ruby@gulf.test\nSubject: {subject}\nMessage-ID: <{message_id}>\n"
    if reply_to:
        headers += f"In-Reply-To: <{reply_to}>\n"
    return (headers + "\nBody text").encode()


def inbox(client, project):
    return client.get(f"/api/projects/{project.pk}/items/").json()


def test_one_project_takes_every_email(mailbox, first):
    item, _ = receive_email(mailbox, email("a@x"))
    assert item.project == first and not item.project_unsure


def test_a_reply_follows_its_thread(mailbox, first, second, user):
    original, _ = receive_email(mailbox, email("a@x"))
    project_placement.move(user, original, second)
    reply, _ = receive_email(mailbox, email("b@x", reply_to="a@x"))
    assert reply.project == second and not reply.project_unsure


def test_a_project_reference_places_it(mailbox, first, second):
    second.mail_references = ["RG-2025"]
    second.save()
    item, _ = receive_email(mailbox, email("a@x", subject="EI-12 under RG-2025"))
    assert item.project == second and not item.project_unsure


def test_two_matching_references_are_not_sure(mailbox, first, second):
    first.mail_references, second.mail_references = ["TC-1"], ["TC-1"]
    first.save()
    second.save()
    item, _ = receive_email(mailbox, email("a@x"))
    assert item.project_unsure


def test_an_unsure_email_waits_in_every_inbox_for_its_owner_only(mailbox, first, second, user, colleague_api):
    item, _ = receive_email(mailbox, email("a@x"))
    assert item.project_unsure and not item.suggestions.exists()  # No event suggestions before a project.
    owner = api_client(user)
    for project in (first, second):
        rows = [row for row in inbox(owner, project) if row["id"] == str(item.pk)]
        assert rows[0]["tab"] == "choose_project" and rows[0]["project_name"] == "Marina Heights"
        assert inbox(colleague_api, project) == []


def test_the_ai_may_choose_a_project(mailbox, first, second, monkeypatch):
    item, _ = receive_email(mailbox, email("a@x"))
    monkeypatch.setattr(project_placement, "get_provider", lambda: Scripted("P2"))  # Projects are listed by name.
    project_placement.choose_with_ai(item.pk)
    item.refresh_from_db()
    assert item.project == second and not item.project_unsure


def test_the_ai_never_guesses(mailbox, first, second, monkeypatch):
    item, _ = receive_email(mailbox, email("a@x"))
    monkeypatch.setattr(project_placement, "get_provider", lambda: Scripted(None))
    project_placement.choose_with_ai(item.pk)
    item.refresh_from_db()
    assert item.project_unsure


def test_moving_leaves_the_first_inbox_with_its_suggestions(mailbox, first, second, user):
    item, _ = receive_email(mailbox, email("a@x"))
    event = services.create_event(user, first, title="Crane breakdown")
    services.link_item(user, item, event)
    AISuggestion.objects.create(project=first, item=item, type="new_event", payload={"title": "Crane"})
    owner = api_client(user)
    preview = owner.post(f"/api/items/{item.pk}/move/", {"project_id": str(second.pk), "preview": True}, format="json").json()
    assert preview == {"leaves": [{"id": str(event.pk), "title": "Crane breakdown"}], "blocked": []}
    result = owner.post(f"/api/items/{item.pk}/move/", {"project_id": str(second.pk)}, format="json").json()
    assert result["undo"] == {"project_id": str(first.pk), "event_ids": [str(event.pk)]}
    assert str(item.pk) not in [row["id"] for row in inbox(owner, first)]
    assert not AISuggestion.objects.filter(item=item, status="pending").exists()
    assert not ItemEventLink.objects.filter(item=item, unlinked_at__isnull=True).exists()
    assert AuditLog.objects.filter(action="item.moved_project").exists()
    # Undo puts it back under the event it left.
    owner.post(f"/api/items/{item.pk}/move/", {"project_id": str(first.pk), "relink_event_ids": [str(event.pk)]}, format="json")
    assert ItemEventLink.objects.filter(item=item, event=event, unlinked_at__isnull=True).exists()


def test_published_work_holds_an_email_in_place(mailbox, first, second, user, monkeypatch):
    item, _ = receive_email(mailbox, email("a@x"))
    monkeypatch.setattr("records.visibility.published_uses", lambda found: ["Claim (published version 1)"])
    response = api_client(user).post(f"/api/items/{item.pk}/move/", {"project_id": str(second.pk)}, format="json")
    assert response.status_code == 400 and "Claim (published version 1)" in response.json()["detail"]


def test_only_the_owner_moves_and_only_to_their_projects(mailbox, first, second, user, colleague_api, other_project):
    item, _ = receive_email(mailbox, email("a@x"))
    assert colleague_api.post(f"/api/items/{item.pk}/move/", {"project_id": str(second.pk)}, format="json").status_code == 404
    response = api_client(user).post(f"/api/items/{item.pk}/move/", {"project_id": str(other_project.pk)}, format="json")
    assert response.status_code == 404


def test_not_relevant_is_one_private_list(mailbox, first, second, user, colleague_api):
    item, _ = receive_email(mailbox, email("a@x"))
    project_placement.move(user, item, first)  # Two projects and no clue, so it was waiting for a project.
    item.refresh_from_db()
    item.not_relevant = True
    item.save()
    owner = api_client(user)
    assert [row["tab"] for row in inbox(owner, second) if row["id"] == str(item.pk)] == ["not_relevant"]
    assert inbox(colleague_api, first) == [] and inbox(colleague_api, second) == []
    # Moving it out asks for the project; choosing its own project just makes it relevant again.
    api_client(user).post(f"/api/items/{item.pk}/move/", {"project_id": str(first.pk)}, format="json")
    item.refresh_from_db()
    assert not item.not_relevant and item.project == first


def test_one_mailbox_for_every_project(first, second, user):
    issue_forwarding_token(user, first, "ruby@gulf.test")
    issue_forwarding_token(user, second, "ruby@gulf.test")
    assert MailboxConnection.objects.filter(user=user).count() == 1
    assert personal_mailbox(user).project == first


def test_an_older_second_address_does_not_add_the_email_twice(first, second, user):
    one = MailboxConnection.objects.create(project=first, user=user, connected_at=timezone.now())
    two = MailboxConnection.objects.create(project=second, user=user, connected_at=timezone.now())
    receive_email(one, email("a@x"))
    _, created = receive_email(two, email("a@x"))
    assert not created and Item.objects.count() == 1


def tab(client, project, item):
    return [row["tab"] for row in inbox(client, project) if row["id"] == str(item.pk)]


def test_an_email_set_aside_stops_waiting_for_a_project(mailbox, first, second, user):
    item, _ = receive_email(mailbox, email("a@x"))
    owner = api_client(user)
    owner.post(f"/api/projects/{first.pk}/items/{item.pk}/not-relevant/")
    assert tab(owner, first, item) == ["not_relevant"] and tab(owner, second, item) == ["not_relevant"]
    # Moved back, it still has no project, so it asks again rather than suggesting events.
    owner.post(f"/api/projects/{first.pk}/items/{item.pk}/relevant/")
    assert tab(owner, first, item) == ["choose_project"] and not item.suggestions.exists()


def test_a_filed_email_stops_waiting_for_a_project(mailbox, first, second, user):
    item, _ = receive_email(mailbox, email("a@x"))
    services.link_item(user, item, services.create_event(user, first, title="Crane breakdown"))
    item.refresh_from_db()
    assert not item.project_unsure
    assert tab(api_client(user), first, item) == ["filed"] and tab(api_client(user), second, item) == []


@pytest.mark.parametrize("decision", ["filed", "not relevant"])
def test_the_ai_never_undoes_a_decision_made_while_it_was_reading(mailbox, first, second, user, monkeypatch, decision):
    item, _ = receive_email(mailbox, email("a@x"))
    event = services.create_event(user, first, title="Crane breakdown")

    class Slow(Scripted):
        def complete(self, instructions, input):
            fresh = Item.objects.get(pk=item.pk)
            if decision == "filed":
                services.link_item(user, fresh, event)
            else:
                services.mark_not_relevant(user, fresh)
            return super().complete(instructions, input)

    monkeypatch.setattr(project_placement, "get_provider", lambda: Slow("P2"))
    project_placement.choose_with_ai(item.pk)
    item.refresh_from_db()
    assert item.project == first
    assert item.not_relevant is (decision == "not relevant")
    assert item.event_links.filter(unlinked_at__isnull=True).exists() is (decision == "filed")


def test_noise_goes_to_not_relevant_instead_of_asking_for_a_project(mailbox, first, second, user, monkeypatch):
    item, _ = receive_email(mailbox, email("a@x", subject="Your parcel is on its way"))
    monkeypatch.setattr(project_placement, "get_provider", lambda: Scripted(None, noise=True, reason="A delivery notice."))
    project_placement.choose_with_ai(item.pk)
    row = next(row for row in inbox(api_client(user), second) if row["id"] == str(item.pk))
    assert row["tab"] == "not_relevant" and row["suggestion"]["reason"] == "A delivery notice."


def test_an_email_about_a_project_is_never_noise(mailbox, first, second, monkeypatch):
    item, _ = receive_email(mailbox, email("a@x"))
    monkeypatch.setattr(project_placement, "get_provider", lambda: Scripted("P2", noise=True))
    project_placement.choose_with_ai(item.pk)
    item.refresh_from_db()
    assert item.project == second and not item.not_relevant


def test_your_own_email_is_never_set_aside_by_the_ai(mailbox, first, second, monkeypatch):
    raw = email("a@x", subject="Lunch Thursday?").replace(b"From: Omar <o@engineer.example>", b"From: ruby@gulf.test")
    item, _ = receive_email(mailbox, raw)
    monkeypatch.setattr(project_placement, "get_provider", lambda: Scripted(None, noise=True))
    project_placement.choose_with_ai(item.pk)
    item.refresh_from_db()
    assert item.project_unsure and not item.not_relevant


def test_phishing_is_set_aside_without_the_ai(mailbox, first, second, monkeypatch):
    monkeypatch.setattr("records.phishing.check", lambda *args: "The sender isn't DocuSign.")
    item, _ = receive_email(mailbox, email("a@x", subject="DocuSign: IPC 7 payment release"))
    project_placement.choose_with_ai(item.pk)
    item.refresh_from_db()
    assert item.not_relevant and item.suspicious_reason == "The sender isn't DocuSign."


def test_the_ai_sees_each_projects_events_and_people(mailbox, first, second, user, colleague, monkeypatch):
    services.create_event(user, second, title="Dewatering at Building D")
    known, _ = receive_email(mailbox, email("k@x"))
    services.link_item(user, known, services.create_event(user, first, title="Crane breakdown"))
    # A colleague's private record gives nothing away.
    theirs = MailboxConnection.objects.create(project=second, user=colleague, address="noor@gulf.test", connected_at=timezone.now())
    ProjectMembership.objects.create(project=second, user=colleague, role="member")
    raw = email("n@x").replace(b"Omar <o@engineer.example>", b"Maya <m@law.example>")
    private, _ = receive_email(theirs, raw)
    services.file_item(colleague, private, list(Event.objects.filter(project=second)), private=True)

    item, _ = receive_email(mailbox, email("a@x", subject="Pump hire"))
    ai = Scripted(None)
    monkeypatch.setattr(project_placement, "get_provider", lambda: ai)
    project_placement.choose_with_ai(item.pk)
    marina, reem = [line for line in ai.prompt.splitlines() if line.startswith("[P")]
    assert "Open events: Crane breakdown." in marina and "Omar <o@engineer.example>" in marina
    assert "Dewatering at Building D" in reem and "Omar" not in reem and "Maya" not in ai.prompt
    assert "From: Omar <o@engineer.example>" in ai.prompt.split("<email>")[1]
