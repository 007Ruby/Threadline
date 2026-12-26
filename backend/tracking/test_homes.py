"""A record links to wherever it lives: an event, a payment or a variation."""
from datetime import date

import pytest

from conftest import api_client
from projects.models import ProjectMembership
from records import services
from records.models import Event
from tracking.homes import home_of, record_link, reference
from tracking.models import Payment, Variation


@pytest.fixture
def variation(project, user):
    ProjectMembership.objects.create(project=project, user=user, role="manager")
    return Variation.objects.create(project=project, title="Podium waterproofing", reference="EI-044", instructed_on=date(2026, 12, 14))


def test_each_kind_has_its_own_page(project, user, variation):
    event = services.create_event(user, project, title="Crane breakdown")
    payment = Payment.objects.create(project=project, month=date(2026, 10, 1))
    assert home_of(event)["link"] == f"/events/{event.pk}"
    assert record_link(home_of(payment.file), "r1") == f"/payments?payment={payment.pk}&item=r1"
    assert record_link(home_of(variation.file), "r1") == f"/variations/{variation.pk}?item=r1"
    assert reference(event) == {"id": str(event.pk), "title": "Crane breakdown"}
    assert reference(variation.file)["variation_id"] == str(variation.pk)


def test_a_variations_file_is_never_listed_as_an_event(project, user, variation):
    assert not Event.objects.filter(project=project).exists() and Event.files.filter(project=project).count() == 1
    assert api_client(user).get(f"/api/projects/{project.pk}/events/").json() == []


def test_opening_the_file_points_to_the_variation(project, user, variation):
    found = api_client(user).get(f"/api/projects/{project.pk}/events/{variation.file_id}/").json()
    assert found == {"id": str(variation.file_id), "title": "Podium waterproofing", "variation_id": str(variation.pk)}


def test_the_file_follows_a_new_title_and_goes_with_it(variation):
    variation.title = "Podium and planter waterproofing"
    variation.save()
    variation.file.refresh_from_db()
    assert variation.file.title == "Podium and planter waterproofing"
    variation.delete()
    assert not Event.files.exists()
