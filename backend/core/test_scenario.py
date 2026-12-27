from datetime import date
from types import SimpleNamespace

import pytest
from django.utils import timezone

from core.scenario import Scenario, ScenarioError, load_contract
from projects.models import MailboxConnection
from records.models import EmailDetail, Event

PART_I = "Part I — General Conditions of Contract"


def scenario(**overrides):
    data = {
        "EVENTS": [{"key": "e", "title": "Rain", "description": "Storm.", "days_ago": 3, "type": "site_conditions"}],
        "EMAILS": [
            {"key": "a", "subject": "Notice", "body": "We give notice.", "from": "Me <{you}>", "to": "x@y.example",
             "direction": "sent", "days_ago": 2, "event": "e"},
            {"key": "b", "subject": "RE: Notice", "body": "Noted.", "from": "x@y.example", "to": "{you}",
             "direction": "received", "days_ago": 1, "responds_to": "a", "event": "e"},
        ],
        "ACTIONS": [], "SUGGESTED_DUE_DATES": [], "NOTES": [],
        "DEADLINES": [{"event": "e", "action": "Detailed claim", "start_days_ago": 2, "period_days": 42, "status": "open",
                       "start": "a", "clause": (PART_I, "20.1"), "quote": "submit a fully detailed claim within 42 days"}],
    }
    data.update(overrides)
    return SimpleNamespace(**data)


@pytest.fixture
def mailbox(project, user):
    load_contract(user, project, [])
    return MailboxConnection.objects.create(project=project, user=user, address="me@mail.example", connected_at=timezone.now())


def test_loads_a_scenario_with_dates_counted_back(user, project, mailbox):
    Scenario(scenario(), user, project, mailbox, date(2026, 12, 6), id_prefix="t").load()
    event = Event.objects.get(project=project)
    assert event.occurred_on == date(2026, 12, 3)
    sent = EmailDetail.objects.get(graph_message_id="t-a")
    assert sent.from_to_cc["from"] == "Me <me@mail.example>" and sent.internet_message_id == "t-a@buildco.example"
    assert EmailDetail.objects.get(graph_message_id="t-b").item.responds_to == sent.item
    assert event.deadlines.get().due_date == date(2027, 1, 15)


def test_refuses_a_quote_that_is_not_in_the_clause(user, project, mailbox):
    bad = scenario(DEADLINES=[{**scenario().DEADLINES[0], "quote": "within 99 days"}])
    with pytest.raises(ScenarioError, match="20.1"):
        Scenario(bad, user, project, mailbox, date(2026, 12, 6), id_prefix="t").load()
