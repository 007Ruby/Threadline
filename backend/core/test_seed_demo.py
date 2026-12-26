import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, override_settings

from accounts.models import User
from contracts.models import ContractChunk, ContractPart
from core import demo_data as demo
from records.models import Deadline, EmailDetail, Event
from records.selectors import inbox_items, item_tab

pytestmark = pytest.mark.django_db


@pytest.fixture
def seeded():
    with override_settings(DEBUG=True):
        call_command("seed_demo")
    return User.objects.get(username=demo.USERNAME)


def test_demo_user_can_sign_in(seeded):
    client = Client()
    response = client.post("/api/auth/login/", {"username": "demo", "password": demo.PASSWORD}, content_type="application/json")
    assert response.status_code == 200
    assert [project["name"] for project in client.get("/api/projects/").json()] == ["Reem Gardens — Package 2"]


def test_demo_records_are_created(seeded):
    assert Event.objects.count() == len(demo.EVENTS)
    assert EmailDetail.objects.count() == len(demo.EMAILS)
    assert Deadline.objects.filter(status="open").count() == 2


def test_inbox_has_items_in_every_tab(seeded):
    project = seeded.projects.get()
    tabs = {item_tab(item) for item in inbox_items(project, project.owner)}
    assert tabs == {"action", "filed", "not_relevant", "you"}


def test_replies_link_to_the_email_they_answer(seeded):
    reply = EmailDetail.objects.get(graph_message_id="demo-rfi-023-reply").item
    assert reply.responds_to.title.startswith("RFI-023")


def test_contract_is_loaded_with_its_priority_confirmed(seeded):
    assert ContractChunk.objects.filter(clause_refs__overlap=["20.1"]).exists()
    ranked = list(ContractPart.objects.order_by("precedence_rank").values_list("name", flat=True))
    assert ranked == demo.PART_PRIORITY


def test_running_again_changes_nothing(seeded):
    with override_settings(DEBUG=True):
        call_command("seed_demo")
    assert User.objects.filter(username="demo").count() == 1
    assert Event.objects.count() == len(demo.EVENTS)


def test_refuses_to_run_without_debug():
    with override_settings(DEBUG=False), pytest.raises(CommandError, match="DJANGO_DEBUG"):
        call_command("seed_demo")
    assert not User.objects.exists()


def test_every_demo_due_date_has_a_real_source(seeded):
    from records.quotes import quote_in

    for deadline in Deadline.objects.all():
        assert deadline.source_item and deadline.source_chunk
        assert quote_in(deadline.source_chunk.text, deadline.source_quote)
    assert Deadline.objects.filter(suggestion__isnull=False).count() == 1


def test_the_demo_has_a_due_date_waiting_for_confirmation(seeded):
    from records.models import AISuggestion

    waiting = AISuggestion.objects.get(type="due_date", status="pending")
    assert waiting.event.title == "Late basement MEP drawings" and waiting.item.title == "Basement slab pour on hold"


def test_ipc_5_is_a_late_payment_not_an_event(seeded):
    """A payment is never an event, in the demo as in the app."""
    from tracking import payments
    from tracking.models import Payment

    assert not Event.objects.filter(title__icontains="IPC").exists()
    payment = Payment.objects.get(asked_amount=5400000)
    assert payments.status(payment) == "Overdue" and payments.number(payment) == 5 and payments.unexplained(payment) == 0
    assert payment.file.item_links.count() == 3 and payments.invoice_words(payment).startswith("tax invoice TI-0105")
