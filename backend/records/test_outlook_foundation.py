"""Ready for Outlook later: intake takes Outlook's own message id, and one email arriving by two routes is kept once."""
import pytest
from django.utils import timezone

from projects.models import MailboxConnection
from records.intake import receive_email
from records.models import EmailDetail

pytestmark = pytest.mark.django_db
RAW = b"From: Layla <l.nasser@engineer.example>\nTo: ruby@buildco.example\nSubject: EI-047\nMessage-ID: <ei047@engineer.example>\nDate: Tue, 15 Dec 2026 08:00:00 +0400\n\nPlease price EI-047."


@pytest.fixture
def mailbox(project, user):
    return MailboxConnection.objects.create(project=project, user=user, address="ruby@buildco.example", connected_at=timezone.now())


def test_outlooks_message_id_is_kept_beside_the_header(mailbox):
    item, created = receive_email(mailbox, RAW, graph_message_id="AAMkAGI2THVSAAA=")
    detail = item.email
    assert created and detail.graph_message_id == "AAMkAGI2THVSAAA=" and detail.internet_message_id == "ei047@engineer.example"


def test_the_same_email_by_forwarding_then_outlook_is_kept_once(mailbox):
    forwarded, _ = receive_email(mailbox, RAW)
    again, created = receive_email(mailbox, RAW, graph_message_id="AAMkAGI2THVSAAA=")
    assert again == forwarded and not created and EmailDetail.objects.filter(mailbox=mailbox).count() == 1


def test_outlook_sending_the_same_message_twice_keeps_one(mailbox):
    receive_email(mailbox, RAW, graph_message_id="AAMkAGI2THVSAAA=")
    _, created = receive_email(mailbox, RAW.replace(b"ei047@", b"other@"), graph_message_id="AAMkAGI2THVSAAA=")
    assert not created


def test_without_outlook_nothing_changes(mailbox):
    item, _ = receive_email(mailbox, RAW)
    assert item.email.graph_message_id == "ei047@engineer.example"
