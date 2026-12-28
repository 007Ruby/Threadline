from datetime import date

import pytest
from rest_framework.exceptions import ValidationError

from assistant.chat import ask
from assistant.models import ChatMessage, Citation
from assistant.services import create_note, delete_note
from core.ai import FakeProvider
from records import services


class ScriptedProvider(FakeProvider):
    def __init__(self, answer):
        self.answer = answer
        self.calls = []

    def complete(self, instructions, input):
        self.calls.append({"instructions": instructions, "input": input})
        return self.answer


@pytest.fixture
def event(project, user):
    event = services.create_event(user, project, title="Late drawings")
    item = services.create_manual_item(user, project, "RFI-023", "Drawings outstanding", date(2026, 10, 1))
    services.link_item(user, item, event)
    return event


def test_answer_and_question_are_saved_in_a_new_thread(project, user, event):
    thread, reply = ask(user, project, ScriptedProvider("See [E1]."), "What is late?")
    assert [m.role for m in thread.messages.order_by("created_at")] == ["user", "assistant"]
    assert thread.title == "What is late?"


def test_cited_keys_become_citations_and_unknown_keys_are_ignored(project, user, event):
    _, reply = ask(user, project, ScriptedProvider("Late [E1] and [I1], see [C99]."), "x", event_ids=[event.pk])
    citations = {c.key: c for c in reply.citations.all()}
    assert set(citations) == {"E1", "I1"}
    assert citations["E1"].event == event
    assert citations["I1"].excerpt == "Drawings outstanding"


def test_another_projects_event_is_refused(project, user, other_project):
    foreign = services.create_event(other_project.owner, other_project, title="Foreign")
    with pytest.raises(ValidationError):
        ask(user, project, ScriptedProvider("x"), "x", event_ids=[foreign.pk])
    assert not ChatMessage.objects.exists()


def test_earlier_messages_are_sent_as_conversation(project, user, event):
    provider = ScriptedProvider("First answer")
    thread, _ = ask(user, project, provider, "First question")
    ask(user, project, provider, "Second question", thread=thread)
    assert "First question" in provider.calls[1]["input"] and "First answer" in provider.calls[1]["input"]


def test_preferences_reach_the_model(project, user, event):
    create_note(user, project, "preference", "Sign as Contracts Manager")
    provider = ScriptedProvider("x")
    ask(user, project, provider, "Who signs letters?", event_ids=[event.pk])
    assert "Sign as Contracts Manager" in provider.calls[0]["instructions"]
    assert "YOUR TASK" not in provider.calls[0]["instructions"]


def test_a_citation_survives_its_source_being_deleted(project, user):
    note = create_note(user, project, "contract_statement", "Notices by hand")
    _, reply = ask(user, project, ScriptedProvider("Per [N1]."), "How are notices given?")
    delete_note(user, note)
    citation = Citation.objects.get(chat_message=reply)
    assert citation.note is None and citation.excerpt == "Notices by hand"


def test_figures_that_arent_in_the_records_are_marked(project, user, event):
    _, reply = ask(user, project, ScriptedProvider("The drawings were late from 1 October 2026 [I1], by 45 days, costing AED 12,000."), "What is late?", event_ids=[event.pk])
    assert reply.unsourced == ["45 days", "AED 12,000"]
    _, reply = ask(user, project, ScriptedProvider("Yes, AED 9,000."), "Is AED 9,000 right?", event_ids=[event.pk])
    assert reply.unsourced == []  # It's repeating the question.
