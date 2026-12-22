"""The fact sheet, evidence check, claim pack, old drafts and chatbot skills are gone, along with their data."""
import pytest

from records import services

pytestmark = pytest.mark.django_db


def test_their_addresses_no_longer_exist(manager_api, project, user):
    event = services.create_event(user, project, title="Groundwater")
    base = f"/api/projects/{project.pk}"
    gone = [
        ("post", f"{base}/events/{event.pk}/facts/find/"),
        ("post", f"{base}/events/{event.pk}/evidence-check/"),
        ("post", f"{base}/events/{event.pk}/claim-pack/"),
        ("get", f"{base}/events/{event.pk}/drafts/"),
        ("get", f"{base}/chat/skills/"),
    ]
    for method, url in gone:
        assert getattr(manager_api, method)(url).status_code == 404, url


def test_the_event_page_no_longer_sends_their_data(manager_api, project, user):
    event = services.create_event(user, project, title="Groundwater")
    detail = manager_api.get(f"/api/projects/{project.pk}/events/{event.pk}/").json()
    assert not {"facts", "evidence_check", "evidence_nudges", "published", "has_published_claim"} & set(detail)


def test_a_chat_answer_carries_no_draft(manager_api, project):
    body = manager_api.post(f"/api/projects/{project.pk}/chats/", {"message": "Write a claim"}, format="json").json()
    assert "draft" not in body and "draft" not in body["message"]
