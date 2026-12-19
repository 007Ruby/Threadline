import json
from email.message import EmailMessage

import pytest
from django.utils import timezone

from projects.models import MailboxConnection
from records import services
from records.intake import receive_email
from records.models import AISuggestion
from records.phishing import check
from records.triage import suggest_placement

pytestmark = pytest.mark.django_db

DOCUSIGN = (
    'You have a document waiting: "IPC 7 Payment Release". Sign in at docusign-secure-review.example to review and sign '
    "within 24 hours or the payment will be cancelled."
)


def test_flags_a_sender_pretending_to_be_a_known_service():
    reason = check("DocuSign <dse@docusign-secure-review.example>", "DocuSign: IPC 7 payment release", DOCUSIGN)
    assert reason == "It claims to be from Docusign but was sent from docusign-secure-review.example."


def test_genuine_services_and_ordinary_emails_are_not_flagged():
    assert check("DocuSign <dse@na3.docusign.net>", "DocuSign: please sign", "Review and sign at https://na3.docusign.net/x") == ""
    assert check("Layla <l@engineer.example>", "EI-044", "Please submit your proposal this week. Drawings: https://engineer.example/wp-201") == ""
    assert check("Sales <sales@rebar.example>", "Price rise", "Prices rise 12% from 1 January. See https://rebar-news.example") == ""


def test_flags_pressure_to_sign_in_through_another_domain():
    body = "Your mailbox will be suspended. Log in immediately at https://secure-mail-check.example to keep it."
    assert "secure-mail-check.example" in check("IT desk <it@buildco.example>", "Action needed", body)


class Answer:
    def __init__(self, reply):
        self.reply = reply

    def complete(self, instructions, input):
        assert "phishing" in instructions
        return json.dumps(self.reply)

    def embed(self, texts):
        return [[0.0] * 1536 for _ in texts]


def email(project, user, sender, subject, body, direction_from_us=False):
    mailbox = MailboxConnection.objects.create(project=project, user=user, address="us@buildco.example", connected_at=timezone.now())
    message = EmailMessage()
    message["From"] = "Us <us@buildco.example>" if direction_from_us else sender
    message["To"] = sender if direction_from_us else "us@buildco.example"
    message["Subject"], message["Message-ID"] = subject, f"<{subject}@x>"
    message.set_content(body)
    return mailbox, message.as_bytes()


def test_a_flagged_email_is_set_aside_with_its_reason_even_if_the_ai_disagrees(project, user, monkeypatch):
    event = services.create_event(user, project, title="IPC 7 certified short")
    monkeypatch.setattr("records.triage._available_provider", lambda: Answer({"decision": "existing_event", "events": ["E1"], "reason": "IPC 7."}))
    mailbox, raw = email(project, user, "DocuSign <dse@docusign-secure-review.example>", "DocuSign: IPC 7 payment release", DOCUSIGN)
    item, _ = receive_email(mailbox, raw)
    item.refresh_from_db()
    assert item.suspicious_reason.startswith("It claims to be from Docusign") and item.not_relevant
    suggestion = AISuggestion.objects.get(item=item)
    assert suggestion.type == "not_relevant" and suggestion.reason.startswith("Looks like phishing:")
    assert not event.item_links.exists()


def test_the_ais_own_phishing_judgement_also_flags(project, user, monkeypatch):
    reply = {"decision": "not_relevant", "reason": "Fake.", "phishing": "It asks for bank details changes by email."}
    monkeypatch.setattr("records.triage._available_provider", lambda: Answer(reply))
    mailbox, raw = email(project, user, "Accounts <accounts@aquamove.example>", "New bank details", "Please pay invoices to our new account.")
    item, _ = receive_email(mailbox, raw)
    item.refresh_from_db()
    assert item.suspicious_reason == "It asks for bank details changes by email."


def test_your_own_emails_and_emails_marked_relevant_are_never_flagged(project, user, monkeypatch):
    reply = {"decision": "new_event", "title": "Lunch", "description": "", "reason": "Mine.", "phishing": "Odd."}
    monkeypatch.setattr("records.triage._available_provider", lambda: Answer(reply))
    mailbox, raw = email(project, user, "Omar <o@uni.example>", "DocuSign sign in", DOCUSIGN, direction_from_us=True)
    item, _ = receive_email(mailbox, raw)
    item.refresh_from_db()
    assert item.suspicious_reason == "" and not item.not_relevant
    suggest_placement(item, relevant_only=True)
    item.refresh_from_db()
    assert item.suspicious_reason == ""


def test_the_inbox_carries_the_warning(manager_api, project, user, monkeypatch):
    monkeypatch.setattr("records.triage._available_provider", lambda: None)
    mailbox, raw = email(project, user, "DocuSign <dse@docusign-secure-review.example>", "DocuSign: sign", DOCUSIGN)
    item, _ = receive_email(mailbox, raw)
    listed = next(i for i in manager_api.get(f"/api/projects/{project.pk}/items/").json() if i["id"] == str(item.pk))
    assert listed["suspicious_reason"].startswith("It claims to be from Docusign") and listed["tab"] == "not_relevant"
