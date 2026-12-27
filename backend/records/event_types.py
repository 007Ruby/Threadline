"""The five things that can cause an event, in the words the AI is given. A person can always pick another."""
from records.models import Event

T = Event.Type

MEANS = {
    T.VARIATION: "the work itself is changing: the contractor was instructed to change it, or told to do something it thinks is a change",
    T.ACCESS_DELAY: "the contractor can't get to the site, or part of it, when it should have been able to",
    T.INFORMATION_DELAY: "the contractor is waiting for a drawing, an instruction or an answer, or the drawings and the specification don't match",
    T.SITE_CONDITIONS: "the contractor is on site, and what it found there isn't what was expected",
    T.OTHER: "none of the above, such as storm damage or a strike",
}

# Shared by the two places the AI names a cause: a new event from an email, and an event whose cause has changed.
RULES = """- Pick the cause, not the effect. A find on site that closes an area is "site_conditions", not "access_delay".
- Drawings and a specification that don't match are "information_delay", because the contractor is waiting for the
  Engineer to say which is right. The same goes for a site find: it isn't a variation until someone instructs a change.
- "variation" needs words that instruct, request or price a change to the agreed work. An instruction that only tells
  the contractor to do what the contract already requires isn't one.
- "other" means a cause that none of the four describes. It never means you aren't sure."""


def listed():
    """Each type with what it means, for a prompt."""
    return "\n".join(f'- "{key.value}": {means}.' for key, means in MEANS.items())


def label(event_type, type_name=""):
    return type_name or (T(event_type).label if event_type else "")
