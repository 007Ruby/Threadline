import hashlib
import json
from email.message import EmailMessage

import pytest
from django.utils import timezone

from core.simple_pdf import simple_pdf
from projects.models import MailboxConnection
from records.attachments import read_text
from records.intake import receive_email
from records.models import Attachment

pytestmark = pytest.mark.django_db
LETTER = "Under Clause 13 you are instructed to replace the porcelain tiles in the lobbies with Omani marble (EI-047)."


class Reader:
    """Reads every scanned page as the same text, and remembers what the sorting step was given."""

    def __init__(self):
        self.pages = 0
        self.sorted_input = ""

    def read_image(self, image, instructions, mime="image/png"):
        assert image.startswith(b"\x89PNG") or mime != "image/png"
        self.pages += 1
        return "Scanned letter: dewatering pump hire invoice."

    def complete(self, instructions, input):
        self.sorted_input = input
        return json.dumps({"decision": "not_relevant", "reason": "Test."})

    def embed(self, texts):
        return [[0.0] * 1536 for _ in texts]


def test_reads_the_text_layer_of_a_pdf():
    text, source, pages = read_text("EI-047.pdf", "application/pdf", simple_pdf([[LETTER]]), Reader())
    assert LETTER in text and source == "text" and pages == 1


def test_scanned_pages_are_read_by_the_ai_and_capped(settings):
    settings.OCR_MAX_PAGES = 2
    reader = Reader()
    text, source, pages = read_text("scan.pdf", "application/pdf", simple_pdf([[], [], []]), reader)
    assert source == "ocr" and pages == 3 and reader.pages == 2
    assert text.count("Scanned letter") == 2


def test_a_mix_of_text_and_scans_says_so():
    _, source, _ = read_text("mixed.pdf", "application/pdf", simple_pdf([[LETTER], []]), Reader())
    assert source == "mixed"


def test_files_that_cant_be_read_are_kept_unread(settings):
    assert read_text("scan.pdf", "application/pdf", simple_pdf([[]]), None)[1] == "none"
    assert read_text("broken.pdf", "application/pdf", b"%PDF-1.4 not really", Reader())[1] == "none"
    assert read_text("drawing.dwg", "application/octet-stream", b"...", Reader())[1] == "unsupported"
    settings.ATTACHMENT_READ_MAX_BYTES = 10
    assert read_text("big.pdf", "application/pdf", simple_pdf([[LETTER]]), Reader())[1] == "too_large"
    assert read_text("note.txt", "text/plain", b"x" * 20, Reader())[1] == "too_large"


def email_with(project, user, files):
    mailbox = MailboxConnection.objects.create(project=project, user=user, address="us@buildco.example", connected_at=timezone.now())
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = "Layla <l@engineer.example>", "us@buildco.example", "EI-047"
    message["Message-ID"] = "<ei047@x>"
    message.set_content("Please see the attached instruction.")
    for name, data in files:
        message.add_attachment(data, maintype="application", subtype="pdf", filename=name)
    return mailbox, message.as_bytes()


def test_an_emails_attachments_are_kept_read_and_given_to_the_ai(project, user, monkeypatch):
    reader = Reader()
    monkeypatch.setattr("records.attachments._provider", lambda: reader)
    monkeypatch.setattr("records.triage._available_provider", lambda: reader)
    pdf = simple_pdf([[LETTER]])
    mailbox, raw = email_with(project, user, [("EI-047.pdf", pdf)])
    item, _ = receive_email(mailbox, raw)
    attachment = Attachment.objects.get(item=item)
    assert attachment.file.read() == pdf and attachment.sha256 == hashlib.sha256(pdf).hexdigest()
    assert attachment.company_id == project.company_id and attachment.size == len(pdf)
    assert "Omani marble" in reader.sorted_input


def test_an_attachment_that_cant_be_stored_never_loses_the_email(project, user, monkeypatch):
    def broken(item, files):
        raise OSError("disk full")

    monkeypatch.setattr("records.attachments.store_attachments", broken)
    mailbox, raw = email_with(project, user, [("EI-047.pdf", simple_pdf([[LETTER]]))])
    item, created = receive_email(mailbox, raw)
    assert created and item.title == "EI-047"


def test_members_download_attachments_safely(manager_api, project, user, other_project, monkeypatch):
    monkeypatch.setattr("records.attachments._provider", lambda: Reader())
    pdf = simple_pdf([[LETTER]])
    mailbox, raw = email_with(project, user, [("EI-047.pdf", pdf)])
    item, _ = receive_email(mailbox, raw)
    listed = next(i for i in manager_api.get(f"/api/projects/{project.pk}/items/").json() if i["id"] == str(item.pk))
    [file] = listed["files"]
    assert file["filename"] == "EI-047.pdf" and "Omani marble" in file["text"] and file["text_source"] == "text"
    response = manager_api.get(f"/api/projects/{project.pk}/items/{item.pk}/attachments/{file['id']}/")
    assert b"".join(response.streaming_content) == pdf
    assert response["Content-Type"] == "application/octet-stream" and response["X-Content-Type-Options"] == "nosniff"
    assert 'attachment; filename="EI-047.pdf"' in response["Content-Disposition"]
    assert manager_api.get(f"/api/projects/{other_project.pk}/items/{item.pk}/attachments/{file['id']}/").status_code == 404
