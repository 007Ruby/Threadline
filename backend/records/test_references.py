import json
from datetime import date

import pytest

from records import services
from records.models import AISuggestion, Item
from records.references import find_references
from records.triage import suggest_placement

pytestmark = pytest.mark.django_db


def test_finds_references_written_different_ways():
    text = (
        "Engineer's Instruction EI-047 (also EI 47), RFI-112, Interim Payment Certificate No. 7 (IPC 7), Statement No. 7, "
        "invoice INV-2291, drawing ID-410 rev B, our ref AECOM/BC/L/0412. AED 50,400 on 2026-12-10."
    )
    assert find_references(text) == ["EI-047", "RFI-112", "IPC 7", "Statement 7", "INV-2291", "Drawing ID-410", "AECOM/BC/L/0412"]


def test_ordinary_text_has_no_references():
    assert find_references("Please send the pumping records by Thursday. Level 12 pour in 10 days. Grid D3-D7.") == []


def record(project, user, title, body=""):
    return services.create_manual_item(user, project, title, body, date(2026, 12, 10))


class Untouchable:
    """Fails the test if the AI is asked: a shared reference should decide without it."""

    def complete(self, instructions, input):
        raise AssertionError("The AI shouldn't be asked")

    def embed(self, texts):
        return [[0.0] * 1536 for _ in texts]


class Answer:
    def __init__(self):
        self.asked = False

    def complete(self, instructions, input):
        self.asked = True
        return json.dumps({"decision": "new_event", "title": "Other", "description": "", "reason": "New."})

    def embed(self, texts):
        return [[0.0] * 1536 for _ in texts]


def test_a_shared_reference_suggests_its_event_without_the_ai(project, user):
    event = services.create_event(user, project, title="Lobby floor change")
    services.link_item(user, record(project, user, "Engineer's Instruction EI-047"), event)
    chaser = record(project, user, "Proposal for EI 47 still outstanding")
    assert chaser.references == ["EI-047"]
    suggestion = suggest_placement(chaser, Untouchable())
    assert suggestion.event == event and suggestion.confidence == 0.95
    assert suggestion.reason == "It mentions EI-047, as does \"Engineer's Instruction EI-047\", which is filed under this event."


def test_references_shared_with_several_events_are_left_to_the_ai(project, user):
    for title, ref in [("Waterproofing", "EI-044"), ("Payment", "IPC 7")]:
        services.link_item(user, record(project, user, f"About {ref}"), services.create_event(user, project, title=title))
    minutes = record(project, user, "Minutes 18", "Actions: EI-044 proposal; IPC 7 review.")
    provider = Answer()
    assert suggest_placement(minutes, provider).type == AISuggestion.Type.NEW_EVENT and provider.asked


def test_unfiled_and_binned_records_dont_count(project, user):
    record(project, user, "EI-050 draft")
    binned_event = services.create_event(user, project, title="Old")
    services.link_item(user, record(project, user, "EI-050 issued"), binned_event)
    services.bin_event(user, binned_event)
    provider = Answer()
    suggest_placement(record(project, user, "EI-050 chaser"), provider)
    assert provider.asked


def test_attachments_and_the_inbox_carry_references(manager_api, project, user):
    item = record(project, user, "Letter", "Re: RFI-112")
    item.attachments.create(filename="a.pdf", text="See drawing ID-410 rev B.", sha256="x")
    from records.references import refresh_references

    assert refresh_references(item) == ["RFI-112", "Drawing ID-410"]
    event = services.create_event(user, project, title="Drawings")
    services.link_item(user, item, event)
    listed = next(i for i in manager_api.get(f"/api/projects/{project.pk}/items/").json() if i["id"] == str(item.pk))
    assert listed["references"] == ["RFI-112", "Drawing ID-410"]
    assert manager_api.get(f"/api/projects/{project.pk}/events/{event.pk}/").json()["references"] == ["RFI-112", "Drawing ID-410"]
    assert Item.objects.get(pk=item.pk).references == ["RFI-112", "Drawing ID-410"]
