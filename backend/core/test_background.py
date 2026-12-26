import threading
import time
from io import StringIO

from django.core.management import call_command

from core import background


def test_finish_waits_for_work_already_started(settings, monkeypatch):
    settings.AI_INLINE = False
    monkeypatch.setattr(background.transaction, "on_commit", lambda start: start())
    monkeypatch.setattr(background, "close_old_connections", lambda: None)
    done = []
    background.run_after_commit(lambda: (time.sleep(0.2), done.append("read")))
    assert done == []
    background.finish()
    assert done == ["read"] and not background._running


def test_finish_gives_up_after_its_limit(settings, monkeypatch):
    settings.AI_INLINE = False
    monkeypatch.setattr(background.transaction, "on_commit", lambda start: start())
    monkeypatch.setattr(background, "close_old_connections", lambda: None)
    stuck = threading.Event()
    background.run_after_commit(stuck.wait)
    started = time.monotonic()
    background.finish(seconds=0.1)
    assert time.monotonic() - started < 2
    stuck.set()
    background.finish()


def test_checking_mail_once_waits_for_the_ai(settings, monkeypatch, project, user):
    from projects.models import MailboxConnection
    from records.management.commands import sync_mail

    settings.IMAP_USERNAME, settings.IMAP_PASSWORD = "ruby@gmail.example", "x"
    MailboxConnection.objects.create(project=project, user=user, address="ruby@gmail.example", connected_at="2026-12-01T00:00:00Z")
    steps = []
    monkeypatch.setattr(sync_mail.Command, "check_mailboxes", lambda *args: steps.append("check"))
    monkeypatch.setattr(sync_mail, "finish", lambda: steps.append("wait"))
    call_command("sync_mail", once=True, stdout=StringIO())
    assert steps == ["check", "wait"]
