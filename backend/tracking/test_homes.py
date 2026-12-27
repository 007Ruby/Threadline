"""A record links to wherever it lives: an event or a payment."""
from datetime import date

from records import services
from tracking import variations
from tracking.homes import home_of, record_link, reference
from tracking.models import Payment


def test_each_kind_has_its_own_page(project, user):
    event = services.create_event(user, project, title="Crane breakdown")
    payment = Payment.objects.create(project=project, month=date(2026, 10, 1))
    assert home_of(event)["link"] == f"/events/{event.pk}"
    assert record_link(home_of(payment.file), "r1") == f"/payments?payment={payment.pk}&item=r1"
    assert reference(event) == {"id": str(event.pk), "title": "Crane breakdown"}


def test_a_variation_is_opened_as_the_event_it_is(project, user):
    event = variations.add(user, project, "Podium waterproofing").event
    assert home_of(event)["link"] == f"/events/{event.pk}" and reference(event) == {"id": str(event.pk), "title": "Podium waterproofing"}
