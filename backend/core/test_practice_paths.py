"""Every pathway has an example to try, and no suggestion or step exists outside the list of pathways."""
import pytest

from core.test_practice_clinic import both, clinic  # noqa: F401
from core.test_practice_every_step import kinds_in_the_app
from records.models import AISuggestion, Event, Item
from records.quotes import quote_in
from tracking import suggest_ai, suggestions, whats_next
from tracking.models import Payment
from tracking.paths import PATHS

pytestmark = pytest.mark.django_db


def of_card(card, event):
    """A card's name in the list, such as "card:variation_answered:less"."""
    found = AISuggestion.objects.get(pk=card["id"])
    detail = {"mark_sent": "kind", "type_change": "to"}.get(found.type)
    if detail:
        return f"card:{found.type}:{found.payload[detail]}"
    if found.type == "settled_check":
        return f"card:settled_check:{found.ai_values['outcome']}"
    if found.type == "variation_answered":
        answer = "changed" if event.variation.answer else card["form"]["answer"] or "unclear"
        return f"card:variation_answered:{answer}"
    return f"card:{found.type}"


def shown(project):
    """Everything the project shows, by its name in the list."""
    names = set()
    for event in Event.objects.filter(project=project, binned_at=None):
        for step in whats_next.for_event(event, project.owner)["items"]:
            detail = {"first": event.type, "write": step.get("document")}.get(step["kind"])
            names |= {of_card(step["card"], event)} if step["kind"] == "card" else {f"step:{step['kind']}{f':{detail}' if detail else ''}"}
    for payment in Payment.objects.filter(project=project):
        for step in whats_next.for_payment(payment, project.owner)["items"]:
            names.add(f"pay:card:{AISuggestion.objects.get(pk=step['card']['id']).type}" if step["kind"] == "card" else f"pay:{step['kind']}{':part' if (step.get('variation') or {}).get('part_before') else ''}")
    for found in AISuggestion.objects.filter(project=project, type="new_event", status="pending"):
        told = {"requested": ":asked", "noticed": ":noticed"}.get(found.payload.get("began"), ":written" if found.payload.get("in_writing", True) else ":verbal") if found.payload.get("type") == "variation" else ""
        names.add(f"inbox:new_event:{found.payload.get('type') or 'unclear'}{told}")
    return names


def test_every_path_has_an_example_to_try(both):  # noqa: F811
    found = set().union(*(shown(project) for project in both))
    assert sorted(path.shows for path in PATHS if path.shows not in found) == []


def test_nothing_is_suggested_that_isnt_on_the_list():
    listed = {tuple(path.shows.split(":")[:2]) for path in PATHS}
    assert {str(kind.value) for kind in suggestions.KINDS if kind not in suggestions.PAYMENT_STEPS} == {name for where, name in listed if where == "card"}
    assert {path.shows for path in PATHS if path.shows.startswith("pay:card:")} == {f"pay:card:{kind.value}" for kind in suggestions.PAYMENT_STEPS}
    assert {name for where, name in listed if where == "step"} >= kinds_in_the_app(payments=False) - {"card"}
    assert {name for where, name in listed if where in ("step", "pay")} >= kinds_in_the_app() - {"card"}


def test_the_ai_is_told_about_every_suggestion_it_can_make():
    for path in PATHS:
        where, name, *_ = path.shows.split(":")
        if where == "card" and path.by != "code" and name not in suggest_ai.NOT_ASKED_FOR:
            assert f'- "{name}"' in suggest_ai.INSTRUCTIONS, name
    assert all(f'"{document}"' in suggest_ai.INSTRUCTIONS for document in ("notice", "claim", "interim_claim", "final_claim", "rfi", "price", "confirmation"))


def test_it_never_suggests_suspending_or_ending_the_contract():
    from tracking.suggest_checks import SENT_AS

    assert not {"suspension", "termination"} & set(SENT_AS) and not any(word in path.suggests.lower() for path in PATHS for word in ("suspen", "terminat"))
    assert "Never suggest suspending work or terminating the contract" in suggest_ai.INSTRUCTIONS


def test_every_example_quotes_its_own_email(both):  # noqa: F811
    from records.attachments import item_text

    for card in AISuggestion.objects.filter(status="pending"):
        for source in card.sources:
            assert not source["quote"] or quote_in(item_text(Item.objects.get(pk=source["item_id"])), source["quote"]), source["quote"]
        if card.payload.get("type_quote"):
            assert quote_in(f"{card.item.title}\n{item_text(card.item)}", card.payload["type_quote"])
