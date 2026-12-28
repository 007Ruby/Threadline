"""Which figures in a piece of writing can't be found in what it was written from."""
from datetime import date

import pytest

from core.figures import missing

SOURCE = "The gate was shut on 3 December 2026 for 12 days. Standby cost AED 45,000. Notice is due within 28 (twenty-eight) days under Clause 20.1. Rate: 5%."


@pytest.mark.parametrize("text", [
    "The gate was shut on 2026-12-03, for 12 days, costing AED 45,000.00.",
    "On December 3 the gate was shut.",
    "Notice is due within twenty-eight days under Sub-Clause 20.1.",
    "We had 2 crews waiting, and SI-044 and VO-330 refer.",  # Small counts and references aren't figures.
    "You sent it 23 days ago.",
])
def test_what_the_source_says_is_fine(text):
    assert missing(text, SOURCE) == []


@pytest.mark.parametrize("text,absent", [
    ("It cost AED 54,000.", ["AED 54,000"]),
    ("Notice is due within 14 days.", ["14 days"]),
    ("Under Clause 20.2 we claim interest at 9%.", ["Clause 20.2", "9%"]),
    ("It was shut on 4 December 2026.", ["4 December 2026"]),
    ("It was shut on 3 December 2025.", ["3 December 2025"]),
    ("It cost AED 1.2 million.", ["AED 1.2 million"]),
])
def test_what_it_doesnt_say_is_found(text, absent):
    assert missing(text, SOURCE) == absent


def test_a_day_known_some_other_way_counts():
    assert missing("As of 28 December 2026", SOURCE, [date(2026, 12, 28)]) == []
