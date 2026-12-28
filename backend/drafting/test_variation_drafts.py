"""What's written on a variation: a price and time, a confirmation of a verbal instruction, or an RFI."""
from datetime import date

import pytest

from conftest import api_client
from drafting.conftest import Script
from drafting.test_writer import FIRST
from drafting.writer import write_version
from records import services
from tracking import variations

pytestmark = pytest.mark.django_db


@pytest.fixture
def variation(site, user):
    found = variations.add(user, site.event.project, "Podium waterproofing", reference="EI-044", description="Replace the membrane.", instructed_on=date(2026, 12, 14))
    services.file_item(user, site.external, [found.event])
    return found


def start(user, variation, kind):
    return api_client(user).post(f"/api/projects/{variation.project_id}/events/{variation.event_id}/drafts/", {"kind": kind}, format="json")


@pytest.mark.parametrize(("kind", "words"), [("price", "Never estimate, total or round a figure yourself"), ("confirmation", "confirming an instruction that was given verbally")])
def test_each_has_its_own_instructions_and_knows_what_is_recorded(user, variation, script, kind, words):
    script.provider = Script(FIRST)
    body = start(user, variation, kind).json()
    assert body["kind"] == kind and body["event"]["id"] == str(variation.event_id)
    write_version(body["id"])
    prompt = script.provider.prompts[0]
    assert words in prompt and "EI-044: Podium waterproofing: Price not sent." in prompt and "TC-1 gearbox" in prompt
    assert not variation.event.issues.exists()


def test_a_price_is_only_for_a_variation(user, variation, script):
    assert start(user, variation, "suspension").status_code == 400
    services.update_event(user, variation.event, type="access_delay")
    assert start(user, variation, "price").status_code == 400


def test_an_rfi_is_followed_until_it_is_answered(user, variation, script):
    script.provider = Script(FIRST)
    assert start(user, variation, "rfi").status_code == 201
    assert variation.event.issues.get().kind == "question"


def test_its_claim_knows_what_the_variation_agreed(user, variation, script):
    variations.record_price(user, variation, date(2026, 12, 15), "310000", 9)
    variations.record_answer(user, variation, "less", date(2026, 12, 24), "205000", 0)
    variations.claim(user, variation)
    script.provider = Script(FIRST)
    body = api_client(user).post(f"/api/projects/{variation.project_id}/events/{variation.event_id}/drafts/", {"kind": "claim"}, format="json").json()
    write_version(body["id"])
    assert "asking for AED 310,000 and 9 days" in script.provider.prompts[0] and "agreeing AED 205,000 and no extra time" in script.provider.prompts[0]


def test_drafts_stay_private(user, colleague, variation, script):
    start(user, variation, "price")
    url = f"/api/projects/{variation.project_id}/events/{variation.event_id}/"
    assert len(api_client(user).get(url + "drafts/").json()) == 1 and api_client(colleague).get(url + "drafts/").json() == []
    assert api_client(colleague).get(url + "published/").json() == []
