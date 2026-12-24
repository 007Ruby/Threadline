"""The lock while the AI writes: the server refuses changes, a stalled run unlocks, and a late answer is discarded."""
from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from conftest import api_client
from drafting import services
from drafting.conftest import Script
from drafting.models import Draft
from drafting.test_writer import FIRST
from drafting.writer import write_version

pytestmark = pytest.mark.django_db


@pytest.fixture
def writing(site, user, script):
    """A written claim with one comment, now being redrafted."""
    script.provider = Script(FIRST)
    draft = Draft.objects.create(project=site.event.project, kind="claim", event=site.event, author=user)
    write_version(str(draft.pk))
    comment = services.add_comment(user, draft, "Mention the hire rate.")
    services.redraft(user, draft)  # Background work doesn't run inside the test's transaction, so it stays locked.
    draft.refresh_from_db()
    return draft, comment


def test_redrafting_locks_the_draft_with_a_run(writing):
    draft, _ = writing
    assert draft.status == "writing" and draft.writing_run and draft.writing_since


def test_the_server_refuses_every_change_while_the_ai_writes(writing, user):
    draft, comment = writing
    client, base = api_client(user), f"/api/projects/{draft.project_id}/drafts/{draft.pk}"
    attempts = [
        client.post(f"{base}/facts/F1/", {"rejected": True}, format="json"),
        client.post(f"{base}/comments/", {"text": "More"}, format="json"),
        client.post(f"{base}/uploads/", {"file": SimpleUploadedFile("a.txt", b"x")}),
        client.delete(f"{base}/comments/{comment.pk}/"),
        client.post(f"{base}/redraft/"),
        client.post(f"{base}/stronger/"),
        client.post(f"{base}/publish/", {}, format="json"),
    ]
    assert [r.status_code for r in attempts] == [409] * 7
    assert attempts[0].json()["detail"] == "The AI is writing. Try again when it's finished."
    assert client.get(f"{base}/").json()["status"] == "writing"  # Reading still works, so a refresh shows the lock.


def test_a_stalled_run_unlocks_and_keeps_the_version_and_comments(writing, user):
    draft, comment = writing
    Draft.objects.filter(pk=draft.pk).update(writing_since=timezone.now() - timedelta(minutes=4))
    body = api_client(user).get(f"/api/projects/{draft.project_id}/drafts/{draft.pk}/").json()
    assert body["status"] == "failed" and "took too long" in body["error"]
    assert body["versions"] == [1] and body["comments"][0]["id"] == str(comment.pk) and body["can_redraft"]
    assert api_client(user).post(f"/api/projects/{draft.project_id}/drafts/{draft.pk}/facts/F1/", {"rejected": True}, format="json").status_code == 200


def test_a_late_answer_from_a_given_up_run_is_discarded(writing, script):
    draft, _ = writing
    stale_run = str(draft.writing_run)
    Draft.objects.filter(pk=draft.pk).update(writing_since=timezone.now() - timedelta(minutes=4))
    services.unlock_if_stalled(Draft.objects.get(pk=draft.pk))
    script.provider = Script({"replacements": {}, "additions": [], "facts": []})
    write_version(str(draft.pk), stale_run)
    draft.refresh_from_db()
    assert draft.versions.count() == 1 and draft.status == "failed"


def test_the_current_run_saves_its_version_and_unlocks(writing, script):
    draft, _ = writing
    script.provider = Script({"replacements": {}, "additions": [], "facts": []})
    write_version(str(draft.pk), str(draft.writing_run))
    draft.refresh_from_db()
    assert draft.versions.count() == 2 and draft.status == "ready" and draft.writing_run is None


def test_a_failed_run_unlocks_with_the_previous_version(writing):
    from core.ai import AIServiceError

    draft, _ = writing

    class Down(Script):
        def complete(self, instructions, input):
            raise AIServiceError("down")

    from drafting import writer

    writer_get = writer.get_provider
    writer.get_provider = lambda: Down()
    try:
        write_version(str(draft.pk), str(draft.writing_run))
    finally:
        writer.get_provider = writer_get
    draft.refresh_from_db()
    assert draft.status == "failed" and draft.versions.count() == 1 and draft.comments.count() == 1
