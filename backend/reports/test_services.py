from datetime import date

import pytest

from assistant.chat import ask
from audit.models import AuditLog
from core.ai import FakeProvider
from records import services
from records.models import AISuggestion
from reports.models import AIReport
from reports.services import report, review


@pytest.fixture
def ai_deadline(project, user):
    event = services.create_event(user, project, title="Late drawings")
    item = services.create_manual_item(user, project, "Notice sent", "The pour is on hold.", date(2026, 11, 3))
    services.link_item(user, item, event)
    suggestion = AISuggestion.objects.create(
        project=project, event=event, item=item, type="due_date", reason="Notice starts it.",
        payload={"action": "Submit claim", "start_date": "2026-11-03", "period_days": 42, "day_basis": "calendar",
                 "chunk_id": None, "clause_label": "Part I, 20.1", "quote": "within 42 days"},
    )
    return services.confirm_due_date(user, suggestion)


def test_a_report_freezes_the_due_date_and_its_sources(user, ai_deadline, settings):
    settings.OPENAI_CHAT_MODEL = "model-x"
    saved = report(user, "wrong_source", deadline=ai_deadline, comment="Wrong clause", escalate=True)
    snapshot = saved.snapshot
    assert snapshot["due_date"]["clause"]["quote"] == "within 42 days"
    assert snapshot["due_date"]["reason"] == "Notice starts it." and snapshot["start_record_text"] == "The pour is on hold."
    assert snapshot["ai"]["chat_model"] == "model-x" and saved.escalated and saved.comment == "Wrong clause"


def test_reporting_again_updates_the_same_report(user, ai_deadline):
    report(user, "wrong_source", deadline=ai_deadline, comment="First")
    report(user, "wrong_source", deadline=ai_deadline, comment="Second", escalate=True)
    assert AIReport.objects.get().comment == "Second" and AIReport.objects.get().escalated


def test_the_snapshot_survives_the_due_date_being_deleted(user, ai_deadline):
    saved = report(user, "wrong_source", deadline=ai_deadline)
    ai_deadline.delete()
    saved.refresh_from_db()
    assert saved.deadline is None and saved.snapshot["due_date"]["action"] == "Submit claim"


def test_a_dismissed_suggestion_is_frozen_with_its_record(user, ai_deadline):
    suggestion = ai_deadline.suggestion
    saved = report(user, "due_date_dismissed", suggestion=suggestion, comment="Notice was waived")
    assert saved.snapshot["suggestion"]["quote"] == "within 42 days" and saved.snapshot["start_record"]["title"] == "Notice sent"


def test_a_chat_report_keeps_the_question_answer_and_marks_it_unhelpful(project, user):
    _, reply = ask(user, project, FakeProvider(), "What is the notice period?")
    saved = report(user, "chat_answer", chat_message=reply, comment="Missed the Particular Conditions")
    assert saved.snapshot["question"] == "What is the notice period?" and saved.snapshot["answer"] == "Fake answer."
    reply.refresh_from_db()
    assert reply.rating == -1 and reply.rating_reason == "Missed the Particular Conditions"


def test_reviews_are_recorded_in_the_reporting_company(user, ai_deadline, other_project):
    saved = report(user, "wrong_source", deadline=ai_deadline, escalate=True)
    staff = other_project.owner
    review(staff, saved, status="fixed", staff_note="Clause search improved")
    saved.refresh_from_db()
    assert saved.status == "fixed" and saved.reviewed_by == staff
    entry = AuditLog.objects.get(action="ai_report.reviewed")
    assert entry.company == user.company and entry.actor_user == staff
