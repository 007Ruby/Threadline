"""A notice is its own document, and the author can choose records the document must use."""
import pytest

from conftest import api_client
from drafting.conftest import Script
from drafting.models import Draft
from drafting.test_writer import FIRST
from drafting.writer import write_version

pytestmark = pytest.mark.django_db


def start(user, site, **body):
    return api_client(user).post(f"/api/projects/{site.event.project_id}/events/{site.event.pk}/drafts/", body, format="json")


def test_a_notice_is_written_with_its_own_instructions(site, user, script):
    script.provider = Script(FIRST)
    response = start(user, site, kind="notice")
    assert response.status_code == 201 and response.json()["kind"] == "notice"
    write_version(response.json()["id"])
    prompt = script.provider.prompts[0]
    assert "Draft a notice of claim" in prompt and "Never state an" in prompt
    assert "fully detailed claim" not in prompt.split("Draft a notice of claim")[0]


def test_chosen_records_must_be_cited(site, user, script):
    script.provider = Script(FIRST)
    response = start(user, site, kind="claim", required_item_ids=[str(site.internal.pk)])
    draft = Draft.objects.get(pk=response.json()["id"])
    assert draft.required_items == [site.internal.pk]
    write_version(str(draft.pk))
    prompt = script.provider.prompts[0]
    assert "<must_include>\nR1\n</must_include>" in prompt  # The chosen record comes first.
    assert "cite every one of them" in prompt


def test_only_the_events_shared_records_can_be_required(site, user, colleague, project, script):
    site.internal.private = True
    site.internal.save()
    response = start(user, site, kind="claim", required_item_ids=[str(site.internal.pk)])
    assert response.status_code == 400


def test_without_choices_nothing_is_required(site, user, script):
    script.provider = Script(FIRST)
    draft = Draft.objects.get(pk=start(user, site, kind="rfi").json()["id"])
    write_version(str(draft.pk))
    assert "<must_include>" not in script.provider.prompts[0]
