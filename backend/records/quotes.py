"""Checks that a quote is real and says what it's used for. Every AI answer passes these before anyone sees it."""
import re

UNITS = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen"
).split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
# Fewer words than this are in almost any text, so finding them proves nothing.
ENOUGH_WORDS = 4


def normalise(text):
    return " ".join(text.split()).lower()


def quote_in(text, quote):
    """True when the quote appears in the text, ignoring spacing, line breaks and letter case."""
    wanted = normalise(quote)
    return bool(wanted) and wanted in normalise(text)


def long_enough(quote):
    return len(re.findall(r"\w+", quote)) >= ENOUGH_WORDS


def in_words(number):
    if number < 20:
        return UNITS[number]
    tens, units = divmod(number, 10)
    return TENS[tens - 2] + (f"-{UNITS[units]}" if units else "")


NUMBERS = {in_words(n): n for n in range(1, 100)} | {in_words(n).replace("-", " "): n for n in range(1, 100)}
WORDED = "|".join(sorted((re.escape(words) for words in NUMBERS), key=len, reverse=True))
KIND = r"(?:(calendar|working|business|consecutive|clear|full)\s+)?"
# "28 days", "56 (fifty-six) days", "twenty-eight (28) working days", "28-day". Never the 20 in "Clause 20.1".
DAYS = re.compile(rf"(?<![\w.,])(?:(\d{{1,4}})|({WORDED}))(?:\s*\([\w\s-]+\))?[\s-]+{KIND}days?\b", re.I)


def periods(text):
    """Every number of days the text gives, with its kind: [(28, "calendar"), (5, "working")]."""
    return [(int(digits) if digits else NUMBERS[words.lower()], "working" if (kind or "").lower() in ("working", "business") else "calendar")
            for digits, words, kind in DAYS.findall(normalise(text))]


def states_period(quote, days):
    """True when the quote gives this number of days. Another number in it, such as a clause's, doesn't count."""
    return any(found == days for found, _ in periods(quote))


def states_basis(quote, days, basis):
    """True when the quote says this kind of day: working days only where it says so, and calendar days everywhere else."""
    return (days, basis) in periods(quote)
