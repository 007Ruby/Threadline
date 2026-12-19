import json

import pytest

from conftest import api_client
from projects.models import MailboxConnection, ProjectMembership
from records.inbound import MAX_EMAIL_BYTES
from records.models import Item

RAW = b"From: Omar <o.haddad@engineer.example>\nSubject: Transmittal\nMessage-ID: <t1@x>\n\nDrawings attached."


@pytest.fixture
def forwarding(manager_api, project):
    response = manager_api.post(f"/api/projects/{project.pk}/forwarding/", {"address": "Commercial@BuildCo.example"}, format="json")
    assert response.status_code == 201
    return response.json()["url"].replace("http://testserver", "")


def post(client, url, body=RAW, content_type="message/rfc822"):
    return client.generic("POST", url, body, content_type=content_type)


def test_a_posted_email_reaches_the_inbox_once(client, forwarding, project):
    assert post(client, forwarding).json() == {"status": "received"}
    assert post(client, forwarding).json() == {"status": "duplicate"}
    assert Item.objects.get(project=project).title == "Transmittal"


def test_postmark_json_with_the_raw_email_is_accepted(client, forwarding, project):
    body = json.dumps({"RawEmail": RAW.decode(), "Subject": "ignored"})
    assert post(client, forwarding, body, "application/json").status_code == 200
    assert Item.objects.filter(project=project).count() == 1


def test_json_without_the_raw_email_explains_the_setting(client, forwarding):
    response = post(client, forwarding, json.dumps({"Subject": "x"}), "application/json")
    assert response.status_code == 400 and "RawEmail" in response.json()["detail"]


def test_unknown_secrets_get_404(client, forwarding):
    assert post(client, "/api/inbound/email/wrong-secret/").status_code == 404


def test_unreadable_and_oversized_emails_are_refused(client, forwarding):
    assert post(client, forwarding, b"no headers at all").status_code == 400
    too_big = client.generic("POST", forwarding, RAW, content_type="message/rfc822", CONTENT_LENGTH=str(MAX_EMAIL_BYTES + 1))
    assert too_big.status_code == 413


def test_only_post_is_allowed(client, forwarding):
    assert client.get(forwarding).status_code == 405


def test_a_new_secret_replaces_the_old_one(client, manager_api, forwarding, project):
    manager_api.post(f"/api/projects/{project.pk}/forwarding/", {"address": "commercial@buildco.example"}, format="json")
    assert post(client, forwarding).status_code == 404


def test_turning_forwarding_off_stops_the_url(client, manager_api, forwarding, project):
    state = manager_api.delete(f"/api/projects/{project.pk}/forwarding/").json()
    assert state["active"] is False
    assert post(client, forwarding).status_code == 404


def test_only_the_secret_hash_is_stored(forwarding, project):
    token = forwarding.rstrip("/").rsplit("/", 1)[1]
    mailbox = MailboxConnection.objects.get(project=project)
    assert mailbox.inbound_token_hash and token not in mailbox.inbound_token_hash
    assert mailbox.address == "commercial@buildco.example"


def test_each_member_forwards_their_own_mailbox(client, forwarding, project, user, colleague):
    ProjectMembership.objects.create(project=project, user=colleague)
    member = api_client(colleague)
    # A member sees only their own forwarding, so the manager's address isn't shown.
    assert member.get(f"/api/projects/{project.pk}/forwarding/").json() == {"active": False, "address": ""}
    theirs = member.post(f"/api/projects/{project.pk}/forwarding/", {"address": "Noor@BuildCo.example"}, format="json").json()["url"]
    assert post(client, theirs).status_code == 200
    assert post(client, forwarding).status_code == 200
    owners = {m.user: m.address for m in MailboxConnection.objects.filter(project=project)}
    assert owners == {user: "commercial@buildco.example", colleague: "noor@buildco.example"}
    # Turning theirs off leaves the manager's working.
    member.delete(f"/api/projects/{project.pk}/forwarding/")
    assert post(client, theirs).status_code == 404


def test_an_email_belongs_to_the_person_whose_mailbox_it_arrived_in(client, forwarding, project, user):
    post(client, forwarding)
    assert Item.objects.get(project=project).owner == user
