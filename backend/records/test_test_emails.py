from io import StringIO
from pathlib import Path

import pytest
from django.core.management import call_command

from records.email_parsing import parse_email
from records.models import EmailDetail, Item

FOLDER = Path(__file__).resolve().parent / "fixtures" / "test_emails"


def test_every_test_email_is_readable_and_listed_in_the_expectations():
    expected = (FOLDER / "EXPECTED.md").read_text()
    files = sorted(FOLDER.glob("*.eml"))
    assert len(files) == 15
    for path in files:
        email = parse_email(path.read_bytes())
        assert email.subject != "(no subject)" and email.body
        assert path.stem in expected


@pytest.fixture
def demo(settings, db):
    settings.DEBUG = True
    call_command("seed_demo", stdout=StringIO())


def test_test_emails_load_into_the_demo_and_join_their_threads(demo):
    call_command("load_emails", str(FOLDER), "--demo", stdout=StringIO())
    quotation = Item.objects.get(title__startswith="RE: Engineer's Instruction EI-031")
    assert quotation.responds_to.title.startswith("Engineer's Instruction EI-031")
    submittal = Item.objects.get(title__startswith="Submittal SD-118")
    assert submittal.email.direction == EmailDetail.Direction.SENT
    assert EmailDetail.objects.filter(graph_message_id__startswith="test-").count() == 15


def test_the_payment_emails_go_to_payments_with_their_amounts(demo):
    from records.models import AISuggestion
    from tracking.reading import read

    call_command("load_emails", str(FOLDER), "--demo", stdout=StringIO())
    advice = Item.objects.get(title="Payment advice: Interim Payment Certificate No. 5")
    certificate = Item.objects.get(title="Interim Payment Certificate No. 6")
    assert AISuggestion.objects.get(item=advice, status="pending").event.payment.asked_amount == 5400000
    assert AISuggestion.objects.get(item=certificate, status="pending").event.is_payment
    assert read(advice, "receipt")["amount"] == "4250000.00" and read(certificate, "ipc")["amount"] == "3100000.00"
