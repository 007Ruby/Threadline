"""A note added to an event can carry files, kept and read like an email's attachments."""
from datetime import date

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from records import api, services


@pytest.fixture
def event(project, user, manager_api):
    return services.create_event(user, project, title="Groundwater")


def add(manager_api, project, event, *files):
    return manager_api.post(f"/api/projects/{project.pk}/events/{event.pk}/actions/",
                            {"title": "Pumps arrived", "occurred_on": "2026-12-05", "file": list(files)}, format="multipart")


def test_a_note_keeps_its_file_and_it_downloads_from_the_trail(manager_api, project, event):
    assert add(manager_api, project, event, SimpleUploadedFile("delivery.txt", b"2 no. 6-inch pumps", "text/plain")).status_code == 201
    [row] = manager_api.get(f"/api/projects/{project.pk}/events/{event.pk}/").json()["timeline"]
    assert row["title"] == "Pumps arrived" and row["date"] == "2026-12-05" and [f["filename"] for f in row["files"]] == ["delivery.txt"]
    download = manager_api.get(f"/api/projects/{project.pk}/items/{row['id']}/attachments/{row['files'][0]['id']}/")
    assert b"".join(download.streaming_content) == b"2 no. 6-inch pumps"


def test_a_note_needs_no_file(manager_api, project, event, user):
    services.record_action(user, event, "Site visit", "", date(2026, 12, 6))
    assert manager_api.get(f"/api/projects/{project.pk}/events/{event.pk}/").json()["timeline"][0]["files"] == []


def test_files_that_are_too_large_add_nothing(manager_api, project, event, monkeypatch):
    monkeypatch.setattr(api, "MAX_NOTE_BYTES", 5)
    assert add(manager_api, project, event, SimpleUploadedFile("big.txt", b"too many bytes", "text/plain")).status_code == 400
    assert manager_api.get(f"/api/projects/{project.pk}/events/{event.pk}/").json()["timeline"] == []
