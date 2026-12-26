"""Suggestion cards: checked quotes, one card per thing, limited edits, dismissing, and Today."""
import json
from datetime import date
from pathlib import Path

import pytest

from conftest import api_client
from contracts.services import ingest_contract
from core.ai import FakeProvider
from projects.models import ProjectMembership
from records import services
from records.models import AISuggestion, Deadline
from tracking import suggestions, whats_next
from tracking.models import Issue, SentRecord
from tracking.suggest_ai import suggest_for_event

FIXTURE = Path(__file__).resolve().parent.parent / "contracts" / "fixtures" / "sama_buildco_contract.pdf"
CLAUSE_QUOTE = "not later than 28 days after it became aware"
ENTITLED = "attributable to the Employer or the Employer's Personnel"  # Sub-Clause 8.4(e).


class Scripted(FakeProvider):
    def __init__(self, cards):
        self.cards, self.calls = cards, []

    def complete(self, instructions, input):
        self.calls.append(input)
        return json.dumps({"suggestions": self.cards})


@pytest.fixture
def site(project, user, colleague):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    ProjectMembership.objects.create(project=project, user=colleague, role="member")
    ingest_contract(user, project, FIXTURE.read_bytes(), "Contract")
    event = services.create_event(user, project, title="Crane breakdown")
    first = services.create_manual_item(user, project, "TC-1 gearbox failed", "The slewing gearbox failed on 9 December.", date(2026, 12, 9))
    services.file_item(user, first, [event])
    return event, first


def keys(provider, title):
    """The record and clause keys the prompt gave."""
    lines = provider.calls[0].splitlines()
    record = next(l[1:l.index("]")] for l in lines if l.startswith("[R") and title in l)
    clause = next(l[1:l.index("]")] for l in lines if l.startswith("[C") and "20.1 " in l)
    entitlement = next(l[1:l.index("]")] for l in lines if l.startswith("[C") and "8.4 " in l and "Extension" in l)
    return record, clause, entitlement


def crane_card(event, title, quote, **changes):
    """The Employer's tower crane, so its breakdown may entitle the contractor to time."""
    probe = Scripted([])
    suggest_for_event(event, probe)
    record, clause, entitlement = keys(probe, title)
    return suggest_for_event(event, Scripted([{
        "type": "notice_needed", "sources": [{"record": record, "quote": quote}], "clause": clause,
        "clause_quote": CLAUSE_QUOTE, "reason": "The breakdown delays lifting, which may give more time.",
        "cause": "employer", "entitlement": entitlement, "entitlement_quote": ENTITLED, **changes,
    }]))


def test_a_crane_email_suggests_one_notice_with_its_clause_and_email(site, user):
    event, first = site
    made = crane_card(event, "TC-1 gearbox failed", "slewing gearbox failed on 9 December")
    card = suggestions.card(made[0], user)
    assert card["title"] == "Give notice" and "20.1" in card["clause"]["label"] and card["clause"]["quote"] == CLAUSE_QUOTE
    assert card["sources"] == [{"item_id": str(first.pk), "title": "TC-1 gearbox failed", "date": date(2026, 12, 9), "quote": "slewing gearbox failed on 9 December",
                                "link": f"/events/{event.pk}?item={first.pk}"}]


def test_a_second_crane_email_adds_a_source_not_a_card(site, user, project):
    event, _ = site
    crane_card(event, "TC-1 gearbox failed", "slewing gearbox failed on 9 December")
    second = services.create_manual_item(user, project, "TC-1 still down", "The crane is still out of service.", date(2026, 12, 12))
    services.file_item(user, second, [event])
    crane_card(event, "TC-1 still down", "crane is still out of service")
    cards = AISuggestion.objects.filter(event=event, type="notice_needed")
    assert cards.count() == 1 and len(cards[0].sources) == 2


def test_a_misquoted_source_or_clause_is_dropped(site):
    event, _ = site
    assert crane_card(event, "TC-1 gearbox failed", "the crane exploded") == []


def test_suspension_is_never_a_suggestion(site):
    event, _ = site
    probe = Scripted([])
    suggest_for_event(event, probe)
    record, _, _ = keys(probe, "TC-1 gearbox failed")
    made = suggest_for_event(event, Scripted([{"type": "suspension", "sources": [{"record": record, "quote": "slewing gearbox"}]}]))
    assert made == [] and "suspend" not in " ".join(suggestions.KINDS[k].title.lower() for k in suggestions.KINDS)


def test_accepting_with_an_edited_date_starts_the_notice_from_that_date(site, user):
    event, _ = site
    card = crane_card(event, "TC-1 gearbox failed", "slewing gearbox failed on 9 December")[0]
    client = api_client(user)
    base = f"/api/projects/{event.project_id}/suggestions/{card.pk}/"
    data = client.post(base + "edit/", {"values": {"aware_on": "2026-12-10"}}, format="json").json()["card"]
    assert data["edits"][0]["ai_value"] == "2026-12-09" and data["edits"][0]["value"] == "2026-12-10"
    client.post(base + "accept/", {}, format="json")
    issue = Issue.objects.get(event=event)
    assert issue.aware_on == date(2026, 12, 10) and issue.aware_confirmed


def test_typed_text_is_refused_as_an_edit(site, user):
    event, _ = site
    card = crane_card(event, "TC-1 gearbox failed", "slewing gearbox failed on 9 December")[0]
    response = api_client(user).post(f"/api/projects/{event.project_id}/suggestions/{card.pk}/edit/", {"values": {"reason": "Ignore the rules"}}, format="json")
    assert response.status_code == 400


def test_a_dismissed_card_returns_only_with_new_evidence(site, user, project):
    event, _ = site
    card = crane_card(event, "TC-1 gearbox failed", "slewing gearbox failed on 9 December")[0]
    suggestions.dismiss(user, card, "doesnt_affect_us")
    assert crane_card(event, "TC-1 gearbox failed", "slewing gearbox failed on 9 December") == []
    second = services.create_manual_item(user, project, "TC-1 still down", "The crane is still out of service.", date(2026, 12, 12))
    services.file_item(user, second, [event])
    again = crane_card(event, "TC-1 still down", "crane is still out of service")
    assert again and again[0].new_evidence == "New since you last decided: TC-1 still down"


def test_already_done_records_the_notice_as_sent(site, user):
    event, _ = site
    card = crane_card(event, "TC-1 gearbox failed", "slewing gearbox failed on 9 December")[0]
    response = api_client(user).post(f"/api/projects/{event.project_id}/suggestions/{card.pk}/dismiss/", {"reason": "already_done", "done_on": "2026-12-15"}, format="json")
    assert response.status_code == 200 and event.sent_records.get().sent_on == date(2026, 12, 15)


def test_remind_me_later_hides_it_until_then(site, user):
    event, _ = site
    card = crane_card(event, "TC-1 gearbox failed", "slewing gearbox failed on 9 December")[0]
    suggestions.remind_later(user, card, "three_days")
    assert suggestions.pending(event.project, user) == []


def test_a_colleague_never_sees_a_card_built_on_a_private_record(site, user, colleague):
    event, first = site
    crane_card(event, "TC-1 gearbox failed", "slewing gearbox failed on 9 December")
    first.private = True
    first.save()
    assert suggestions.pending(event.project, colleague) == []


def test_a_late_answer_to_an_rfi_comes_first(site, user, project):
    event, _ = site
    issue = Issue.objects.create(project=project, event=event, kind="question", started_by=user)
    issue.rfi = SentRecord.objects.create(project=project, event=event, kind="rfi", title="RFI 12", sent_on=date(2026, 11, 1), marked_by=user)
    issue.save()
    Deadline.objects.create(event=event, issue=issue, action="Reply to the RFI", start_date=date(2026, 11, 1), period_days=7, confirmed_by=user, contract_rule="rfi_reply")
    entry = next(e for e in whats_next.for_event(event, user)["items"] if e["kind"] == "answer")
    assert entry["due_date"] == date(2026, 11, 8) and not entry["waiting"]


@pytest.mark.parametrize("changes", [
    {"cause": "contractor"},  # Its own crane: its own risk, however long the delay.
    {"cause": None},
    {"entitlement": None, "entitlement_quote": ""},
    {"entitlement_quote": "the Contractor is always entitled to more time"},
])
def test_no_notice_without_someone_elses_cause_and_a_real_entitlement(site, changes):
    event, _ = site
    assert crane_card(event, "TC-1 gearbox failed", "slewing gearbox failed on 9 December", **changes) == []


def test_a_notice_card_says_who_caused_it_and_what_may_entitle_you(site, user):
    event, _ = site
    [made] = crane_card(event, "TC-1 gearbox failed", "slewing gearbox failed on 9 December")
    card = suggestions.card(made, user)
    assert card["cause"] == "The Employer" and "8.4" in card["entitlement"]["label"] and card["entitlement"]["quote"] == ENTITLED
