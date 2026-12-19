import json
from datetime import date
from types import SimpleNamespace

import pytest

from audit.models import AuditLog
from records import evidence, services
from records.evidence import check_evidence, latest_check

pytestmark = pytest.mark.django_db
CLAUSE = SimpleNamespace(part="General Conditions", heading="20.2.2 Notice of Claim", text="within 28 days", chunk_id="c1")


class Reply:
    """Answers once with a fixed check, and keeps what it was asked."""

    def __init__(self, data):
        self.data, self.inputs = data, []

    def complete(self, instructions, input):
        self.inputs.append(input)
        return "Here you go: " + json.dumps(self.data)

    def embed(self, texts):
        return [[0.0] * 1536 for _ in texts]


@pytest.fixture(autouse=True)
def one_clause(monkeypatch):
    # The check sees one contract passage, whatever it asks for.
    monkeypatch.setattr(evidence, "contract_strategy", lambda provider: SimpleNamespace(passages=lambda project, q: [CLAUSE]))


@pytest.fixture
def filed(project, user):
    event = services.create_event(user, project, title="Groundwater")
    item = services.create_manual_item(user, project, "Notice of claim", "We give notice of a claim.", date(2026, 11, 20))
    services.link_item(user, item, event)
    return event, item


def test_a_check_keeps_each_need_with_its_records_and_clause(user, filed):
    event, item = filed
    provider = Reply({"summary": "Notice is in; costs are thin.", "needs": [
        {"need": "Notice of claim", "status": "on_file", "why": "Sent 20 Nov.", "records": ["R1"], "clause": "C1"},
        {"need": "Daily pumping logs", "status": "missing", "why": "None filed.", "records": [], "clause": None},
    ]})
    check_evidence(user, event, provider)
    result = latest_check(event)
    assert result["summary"] == "Notice is in; costs are thin."
    assert result["needs"][0]["records"] == [{"id": str(item.pk), "title": "Notice of claim"}]
    assert result["needs"][0]["clause"] == "General Conditions, 20.2.2 Notice of Claim"
    assert result["needs"][1]["status"] == "missing"
    assert "[R1]" in provider.inputs[0] and "[C1]" in provider.inputs[0]
    assert AuditLog.objects.filter(action="event.evidence_checked", before_after__missing=1).exists()


def test_made_up_records_clauses_and_statuses_are_dropped(user, filed):
    event, _ = filed
    check_evidence(user, event, Reply({"needs": [
        {"need": "Programme update", "status": "on_file", "why": "", "records": ["R9"], "clause": "C7"},
        {"need": "Witness statements", "status": "probably", "why": ""},
        {"need": "", "status": "missing"},
        "not a need",
    ]}))
    needs = latest_check(event)["needs"]
    assert needs == [{"need": "Programme update", "status": "on_file", "why": "", "record_ids": [], "clause": "", "records": []}]


def test_an_unreadable_reply_still_records_an_empty_check(user, filed):
    event, _ = filed
    provider = Reply({})
    provider.complete = lambda instructions, input: "no json here"
    check_evidence(user, event, provider)
    assert latest_check(event)["needs"] == []


def test_records_unfiled_after_the_check_drop_out_of_it(user, filed):
    event, item = filed
    check_evidence(user, event, Reply({"needs": [{"need": "Notice", "status": "on_file", "why": "", "records": ["R1"]}]}))
    services.unlink_item(user, item, event)
    assert latest_check(event)["needs"][0]["records"] == []


def test_only_confirmed_facts_are_given_to_the_check(user, project, filed):
    event, item = filed
    services_kwargs = dict(project=project, event=event, item=item, kind="cost", quote="q")
    from records.models import Fact
    Fact.objects.create(label="Pump hire", value="AED 50,400", status="confirmed", **services_kwargs)
    Fact.objects.create(label="Tank hire", value="AED 9,999", status="suggested", **services_kwargs)
    provider = Reply({"needs": []})
    check_evidence(user, event, provider)
    assert "Pump hire: AED 50,400" in provider.inputs[0] and "AED 9,999" not in provider.inputs[0]


def test_the_api_runs_a_check_and_returns_it_with_the_event(manager_api, project, filed, settings):
    event, _ = filed
    api_client = manager_api
    settings.AI_PROVIDER = "fake"
    url = f"/api/projects/{project.pk}/events/{event.pk}/evidence-check/"
    assert api_client.post(url, format="json").status_code == 200
    detail = api_client.get(f"/api/projects/{project.pk}/events/{event.pk}/").json()
    assert detail["evidence_check"]["checked_at"]
    settings.AI_PROVIDER, settings.OPENAI_API_KEY = "openai", ""
    assert api_client.post(url, format="json").status_code == 503


def test_an_unchecked_event_has_no_check(manager_api, project, filed):
    event, _ = filed
    api_client = manager_api
    assert api_client.get(f"/api/projects/{project.pk}/events/{event.pk}/").json()["evidence_check"] is None
