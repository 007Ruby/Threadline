from datetime import date
from pathlib import Path

import pytest

from assistant.context import ContextBuilder
from assistant.services import create_note
from contracts.models import ContractPart
from contracts.services import ingest_contract
from core.ai import FakeProvider
from records import services

FIXTURE = Path(__file__).resolve().parent.parent / "contracts" / "fixtures" / "sama_buildco_contract.pdf"


@pytest.fixture
def records(project, user):
    ingest_contract(user, project, FIXTURE.read_bytes(), "Contract")
    crane = services.create_event(user, project, title="Tower crane breakdown", description="TC-2 out of service")
    item = services.create_manual_item(user, project, "Crane inspection failed", "Slew brake failed. " * 200, date(2026, 11, 1))
    services.link_item(user, item, crane)
    services.create_event(user, project, title="IPC 5 paid late")
    return crane


def build(project, user, question, events=()):
    return ContextBuilder(project, user, FakeProvider()).build(question, events)


def test_contract_passages_are_keyed_and_cited(project, user, records):
    context = build(project, user, "What notice does 20.1 require?")
    clause = next(source for source in context.sources.values() if source.kind == "clause" and "20.1" in source.label)
    assert f"[{clause.key}]" in context.text and clause.chunk_id


def test_unconfirmed_priority_is_stated(project, user, records):
    assert "Not confirmed by the user" in build(project, user, "x").text


def test_confirmed_priority_is_listed_in_order(project, user, records):
    parts = list(ContractPart.objects.filter(project=project).order_by("position"))
    for rank, part in enumerate(reversed(parts), start=1):
        part.precedence_rank = rank
        part.save()
    text = build(project, user, "x").text
    assert f"1. {parts[-1].name}" in text and "Confirmed order" in text


def test_every_event_is_listed(project, user, records):
    text = build(project, user, "anything").text
    assert "Tower crane breakdown" in text and "IPC 5 paid late" in text


def test_attached_event_records_are_included_and_trimmed(project, user, records):
    context = build(project, user, "summarise", [records.pk])
    item = next(source for source in context.sources.values() if source.kind == "item")
    assert item.event_id == str(records.pk)
    assert len(item.excerpt) <= 1501 and item.excerpt.endswith("…")


def test_related_events_are_found_without_attaching(project, user, records):
    assert "Slew brake failed" in build(project, user, "crane breakdown inspection").text


def test_records_are_marked_as_evidence(project, user, records):
    assert "<records>" in build(project, user, "crane", [records.pk]).text


def test_statements_are_shared_and_preferences_are_private(project, user, colleague, records):
    create_note(user, project, "contract_statement", "Notices go by hand")
    create_note(user, project, "preference", "Be brief")
    create_note(colleague, project, "preference", "Be long")
    context = build(project, user, "x")
    assert "Notices go by hand" in context.text
    assert context.preferences == ["Be brief"]
    assert "Be brief" not in context.text


def test_a_project_without_a_contract_says_so(project, user):
    text = build(project, user, "x").text
    assert "No contract has been added" in text and "No matching contract text" in text


def test_preferences_from_another_project_still_reach_the_chatbot(project, user, records):
    from projects.services import create_project

    create_note(user, create_project(user, name="Second"), "preference", "Be brief")
    assert build(project, user, "x").preferences == ["Be brief"]
