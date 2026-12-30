import pytest

from records.quotes import in_words, long_enough, periods, quote_in, states_basis, states_period

CLAUSE = "it shall give notice to the Engineer ... not later than 28 days after it became\naware, or should have become aware"


def test_quotes_match_across_spacing_and_case():
    assert quote_in(CLAUSE, "Not later than 28 days after it became aware")
    assert not quote_in(CLAUSE, "not later than 42 days")
    assert not quote_in(CLAUSE, "   ")


@pytest.mark.parametrize("quote,days,expected", [
    ("within 56 (fifty-six) days after", 56, True),
    ("within fifty six days", 56, True),
    ("within twenty-one days", 21, True),
    ("within 28 days", 2, False),
    ("within 128 days", 28, False),
    ("within a reasonable time", 28, False),
    ("under Sub-Clause 20.1, within 28 days", 20, False),  # The clause's own number.
    ("under Sub-Clause 14, within 28 days", 14, False),
    ("within fourteen days", 4, False),
    ("a period of fifty-six (56) days", 56, True),
    ("a 28-day period", 28, True),
    ("within 1.5 days", 5, False),
])
def test_the_quote_must_state_the_period(quote, days, expected):
    assert states_period(quote, days) is expected


def test_numbers_in_words():
    assert [in_words(n) for n in (7, 14, 42, 90)] == ["seven", "fourteen", "forty-two", "ninety"]


def test_the_kind_of_day_must_match():
    assert states_basis("within 5 working days", 5, "working") and not states_basis("within 5 working days", 5, "calendar")
    assert states_basis("within 28 days", 28, "calendar") and not states_basis("within 28 days", 28, "working")
    assert periods("within 5 (five) working days, and in any case 28 days") == [(5, "working"), (28, "calendar")]


def test_a_few_words_prove_nothing():
    assert long_enough("not later than 28 days") and not long_enough("the Engineer shall")
