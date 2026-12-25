from datetime import timedelta
from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings
from django.utils import timezone

from core import practice_data as practice
from core.practice_tracking import EXTRA_EVENTS
from projects.models import MailboxConnection, Project
from records.fake_imap import FakeImap
from records.mail_sync import sync_mailbox
from records.models import Deadline, Event, Item
from records.selectors import inbox_items, item_tab

pytestmark = pytest.mark.django_db
GMAIL = "ruby@gmail.example"


def seed(username="oid-1", email=GMAIL):
    out = StringIO()
    with override_settings(DEBUG=True):
        call_command("seed_practice", username=username, email=email, stdout=out)
    return out.getvalue()


@pytest.fixture
def seeded(user):
    seed()
    return Project.objects.get(owner=user, name=practice.PROJECT["name"])


def test_adds_the_project_to_the_account_with_its_email(user, seeded):
    mailbox = seeded.mailboxes.get(user=seeded.owner)
    assert mailbox.address == GMAIL and mailbox.status == MailboxConnection.Status.ACTIVE
    assert timezone.now() - mailbox.connected_at < timedelta(minutes=1)
    assert Event.objects.filter(project=seeded).count() == len(practice.EVENTS) + len(EXTRA_EVENTS)


def test_sent_emails_are_from_the_users_address_and_in_the_you_tab(seeded):
    tabs = {item.title: item_tab(item) for item in inbox_items(seeded, seeded.owner)}
    assert tabs["Notice under Sub-Clauses 4.12 and 20.1 — groundwater at Building D"] == "you"
    assert tabs["Office parking passes for January"] == "not_relevant"
    sent = Item.objects.get(project=seeded, title="Notice under Sub-Clauses 4.12 and 20.1 — groundwater at Building D").email
    assert sent.from_to_cc["from"] == f"Contracts manager <{GMAIL}>"
    # Noor's sent statement comes from her own address.
    statement = Item.objects.get(project=seeded, title="Interim Statement No. 7")
    assert statement.owner.username == "noor" and statement.email.from_to_cc["from"] == "Noor Khalil, Quantity Surveyor <noor@buildco.example>"


def test_due_dates_have_real_sources_and_none_is_there_twice(seeded):
    """Due dates come from the contract dates, so there's one claim date, with the clause and the email behind it."""
    from tracking.whats_next import for_event

    groundwater = Event.objects.get(project=seeded, title="Unforeseen groundwater at Building D")
    claim, aware = for_event(groundwater, seeded.owner)["items"]
    assert claim["subject"] == "Fully detailed claim" and claim["due_date"] == timezone.now().date() + timedelta(days=22)
    assert claim["why"]["clause"]["quote"] and claim["why"]["record"]["title"] == "Building D excavation — groundwater at -4.2 m"
    assert aware["kind"] == "aware"
    assert Deadline.objects.filter(event=groundwater, status="open").count() == 1


def test_payment_emails_are_filed_under_their_own_payments(seeded):
    """IPC 7 is a payment, not an event, and no other month's emails are mixed in with it."""
    from tracking.models import Payment

    assert not Event.objects.filter(project=seeded, title__icontains="IPC").exists()
    filed = {p.asked_amount: set(p.file.item_links.values_list("item__title", flat=True)) for p in Payment.objects.filter(project=seeded)}
    assert filed[4850000] == {"Interim Statement No. 7", "Interim Payment Certificate No. 7"}
    assert filed[2900000] == {"Interim Payment Certificate No. 6"} and filed[3600000] == {"Remittance advice — IPC 5"}


def test_running_again_changes_nothing(seeded):
    assert "already has the practice project" in seed()
    assert Project.objects.filter(name=practice.PROJECT["name"]).count() == 1


def test_explains_an_unknown_account(db):
    with pytest.raises(CommandError, match="No account called nobody"):
        seed(username="nobody")


def test_refuses_to_run_without_debug(user):
    with override_settings(DEBUG=False), pytest.raises(CommandError, match="DJANGO_DEBUG"):
        call_command("seed_practice", username="oid-1", email=GMAIL)


def test_new_gmail_emails_reach_the_practice_project(seeded):
    imap = FakeImap()
    imap.add("INBOX", 1, b"From: Ruby <ruby@uni.example>\nTo: ruby@gmail.example\nSubject: Steel price rise\n"
                         b"Message-ID: <steel@x>\n\nRebar is up 12%.")
    sync_mailbox(imap, seeded.mailboxes.get(user=seeded.owner))
    assert {item.title: item_tab(item) for item in inbox_items(seeded, seeded.owner)}["Steel price rise"] == "action"


def test_the_drafting_cases_are_ready_to_try(user, seeded):
    """An unfiled email, a private email, internal sources and a published claim that resets cleanly."""
    hire = Item.objects.get(project=seeded, title="Mobile crane hire — extend to 31 December?")
    assert hire.owner == user and not hire.event_links.exists()
    service = Item.objects.get(project=seeded, title="TC-1 service record — gearbox service postponed")
    assert service.private and service.event_links.exists()
    user.company.refresh_from_db()
    assert user.company.email_domains == [practice.COMPANY_DOMAIN]
    from accounts.domains import company_addresses, is_internal

    site = Item.objects.get(project=seeded, title="TC-1 out of service — slewing gearbox")
    assert is_internal(site, user.company.email_domains, company_addresses(user.company))
    assert not is_internal(hire, user.company.email_domains, company_addresses(user.company))


def test_reset_works_after_a_claim_was_published(user, seeded):
    from drafting.models import Draft, DraftVersion, Publication

    event = Event.objects.get(project=seeded, title="Tower crane TC-1 breakdown")
    draft = Draft.objects.create(project=seeded, kind="claim", event=event, author=user, status="ready")
    version = DraftVersion.objects.create(draft=draft, number=1, content={"sections": []})
    Publication.objects.create(project=seeded, draft=draft, number=1, version=version, title="Claim", published_by=user)
    out = StringIO()
    with override_settings(DEBUG=True):
        call_command("seed_practice", username="oid-1", email=GMAIL, reset=True, stdout=out)
    assert not Publication.objects.exists()
    assert Project.objects.filter(owner=user, name=practice.PROJECT["name"]).count() == 1


def test_history_recipients_are_a_list_like_real_emails(seeded):
    """Screens list recipients one by one, so a single recipient must still be a list."""
    site = Item.objects.get(project=seeded, title="TC-1 out of service — slewing gearbox").email
    assert site.from_to_cc["to"] == [f"Contracts manager <{GMAIL}>"]


def test_a_site_note_with_a_photo_is_ready_for_the_approval_popup(user, seeded):
    """Typed into Threadline, so internal: drafts may use it after approval, and the photo can become an appendix."""
    from accounts.domains import company_addresses, company_domains, is_internal

    note = Item.objects.get(project=seeded, title="Lifting crews on standby")
    photo = note.attachments.get()
    assert photo.filename == "TC-1 standby crews.png" and photo.file.read(8) == b"\x89PNG\r\n\x1a\n"
    assert not note.private and is_internal(note, company_domains(user.company), company_addresses(user.company))
