"""The practice project has a variation at each point, so every step can be tried by hand."""
import pytest

from core.test_practice_tracking import seeded  # noqa: F401
from tracking import variations, whats_next
from tracking.models import Payment, Variation

pytestmark = pytest.mark.django_db


def test_there_is_one_at_each_point(seeded):  # noqa: F811
    found = {v.title: v for v in Variation.objects.filter(project=seeded)}
    assert {title: variations.stage(v) for title, v in found.items()} == {
        "Podium waterproofing change (EI-044)": "price", "Door hardware, Building B": "verbal", "Rooftop plant move": "decide", "Balcony screens": "statement",
        "Extra fire doors": "statement", "Basement lighting": "price", "Handrail finish": "answer",
        "Thicker lobby stone": "accepted", "Roof garden": "price", "Smart meters": "answer", "Podium planters": "statement",
        "Stair nosing colour": "verbal",
    }
    assert found["Podium waterproofing change (EI-044)"].reference == "EI-044" and variations.claimed(found["Balcony screens"])


def test_both_cards_open_a_form_that_is_filled_in(seeded):  # noqa: F811
    forms = {}
    for title in ("Basement lighting", "Handrail finish"):
        [step] = [s for s in whats_next.for_event(Variation.objects.get(project=seeded, event__title=title).event, seeded.owner)["items"] if s["kind"] == "card"]
        forms[title] = step["card"]["form"]
    assert (forms["Basement lighting"]["amount"], forms["Basement lighting"]["days"]) == ("42500.00", 3)
    assert (forms["Handrail finish"]["answer"], forms["Handrail finish"]["days"]) == ("agreed", 2)


def test_the_next_statement_asks_about_agreed_money(seeded):  # noqa: F811
    asked = [step["title"] for payment in Payment.objects.filter(project=seeded, closed_on__isnull=True)
             for step in whats_next.for_payment(payment, seeded.owner)["items"] if step["kind"] == "variation"]
    assert sorted(asked) == ["Include the AED 150,000 agreed for “Balcony screens”?", "Include the AED 205,000 agreed for “Rooftop plant move”?", "Include the AED 310,000 agreed for “Podium planters”?", "Include the AED 76,000 agreed for “Extra fire doors”?"]


def test_every_practice_event_says_what_caused_it(seeded):  # noqa: F811
    from records.models import Event

    types = list(Event.objects.filter(project=seeded).values_list("type", flat=True))
    assert all(types) and set(types) == set(Event.Type.values)
