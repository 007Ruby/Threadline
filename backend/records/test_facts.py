import json
from datetime import date

import pytest

from audit.models import AuditLog
from records import services
from records.facts import extract_facts, find_facts
from records.models import Fact

pytestmark = pytest.mark.django_db
INVOICE = "Two pumps and a settlement tank for 21 days at AED 2,400 a day: AED 50,400 plus VAT. Hire began 19 November 2026."


class Facts:
    def __init__(self, facts):
        self.facts = facts
        self.calls = 0

    def complete(self, instructions, input):
        self.calls += 1
        return json.dumps({"facts": self.facts})

    def embed(self, texts):
        return [[0.0] * 1536 for _ in texts]


GOOD = [
    {"kind": "cost", "label": "Pump hire cost", "value": "AED 50,400", "quote": "AED 50,400 plus VAT", "number": 50400, "currency": "AED"},
    {"kind": "duration", "label": "Hire period", "value": "21 days", "quote": "for 21 days", "number": 21, "currency": "days"},
    {"kind": "date", "label": "Hire began", "value": "19 Nov 2026", "quote": "Hire began 19 November 2026", "date": "2026-11-19"},
]


@pytest.fixture
def filed(project, user):
    event = services.create_event(user, project, title="Groundwater")
    item = services.create_manual_item(user, project, "Invoice INV-2291", INVOICE, date(2026, 12, 10))
    services.link_item(user, item, event)
    return event, item


def test_facts_are_found_with_their_quotes_and_kept_as_suggestions(filed):
    event, item = filed
    created = extract_facts(event, item, Facts(GOOD))
    assert [(f.kind, f.value) for f in created] == [("cost", "AED 50,400"), ("duration", "21 days"), ("date", "19 Nov 2026")]
    cost = created[0]
    assert cost.value_number == 50400 and cost.currency == "AED" and cost.status == "suggested"
    assert created[2].value_date == date(2026, 11, 19) and created[2].value_number is None


def test_misquoted_malformed_and_repeated_facts_are_dropped(filed):
    event, item = filed
    bad = GOOD[:1] + [
        {"kind": "cost", "label": "Invented", "value": "AED 99,000", "quote": "AED 99,000 for extras"},
        {"kind": "mood", "label": "Odd", "value": "x", "quote": "for 21 days"},
        {"kind": "cost", "label": "", "value": "AED 1", "quote": "for 21 days"},
        GOOD[0],
    ]
    assert [f.label for f in extract_facts(event, item, Facts(bad))] == ["Pump hire cost"]


def test_each_record_is_read_once_per_event(filed, project, user):
    event, item = filed
    provider = Facts(GOOD)
    extract_facts(event, item, provider)
    assert extract_facts(event, item, provider) == [] and provider.calls == 1
    other = services.create_manual_item(user, project, "Site note", "Pumps running.", date(2026, 12, 11))
    services.link_item(user, other, event)
    assert find_facts(event, Facts([]), user) == 0
    assert find_facts(event, provider, user) == 0 and provider.calls == 1


def test_confirming_and_dismissing_through_the_api(manager_api, filed, project):
    event, item = filed
    extract_facts(event, item, Facts(GOOD))
    facts = manager_api.get(f"/api/projects/{project.pk}/events/{event.pk}/").json()["facts"]
    assert [f["label"] for f in facts] == ["Pump hire cost", "Hire began", "Hire period"]
    assert facts[0]["item_title"] == "Invoice INV-2291" and facts[0]["number"] == "50400.00"
    confirmed = manager_api.post(f"/api/projects/{project.pk}/facts/{facts[0]['id']}/", {"status": "confirmed"}).json()
    assert confirmed["status"] == "confirmed"
    manager_api.post(f"/api/projects/{project.pk}/facts/{facts[1]['id']}/", {"status": "dismissed"})
    assert manager_api.post(f"/api/projects/{project.pk}/facts/{facts[1]['id']}/", {"status": "maybe"}).status_code == 400
    assert AuditLog.objects.filter(action="fact.confirmed").count() == 1


def test_only_confirmed_facts_reach_the_chatbot(filed, project, user):
    from assistant.context import ContextBuilder

    event, item = filed
    created = extract_facts(event, item, Facts(GOOD))
    services_fact = created[0]
    from records.facts import decide_fact

    decide_fact(user, services_fact, Fact.Status.CONFIRMED)
    block = ContextBuilder(project, user, None)._one_event(event)
    assert "Confirmed cost: Pump hire cost: AED 50,400" in block and "Hire period" not in block


def test_facts_from_records_no_longer_filed_drop_out(manager_api, filed, project, user):
    event, item = filed
    extract_facts(event, item, Facts(GOOD))
    services.unlink_item(user, item, event)
    assert manager_api.get(f"/api/projects/{project.pk}/events/{event.pk}/").json()["facts"] == []
