"""Practice variations, one at each point: said out loud, waiting for a price, not agreed, claimed, agreed, and two cards.

Each step goes through the same code as the app. The amounts and changes are made up for practice.
"""
from datetime import timedelta

from django.utils import timezone

from records import services
from records.models import AISuggestion
from tracking import issues, sending, suggestions, variations
from tracking.models import SentRecord

T = AISuggestion.Type
TITLES = ["Level 3 doors, drawings against specification", "Door hardware, Building B", "Rooftop plant move", "Balcony screens", "Extra fire doors", "Basement lighting", "Handrail finish",
          "Thicker lobby stone", "Roof garden", "Smart meters", "Podium planters"]


def seed(user, project, events):
    today = timezone.localdate()
    ago = lambda days: today - timedelta(days=days)  # noqa: E731

    def record(variation, title, body, days):
        item = services.create_manual_item(user, project, title, body, ago(days))
        services.file_item(user, item, [variation.event])
        return item

    def add(title, reference, days, told="", **more):
        variation = variations.add(user, project, title, reference=reference, instructed_on=ago(days), **more)
        if told:
            record(variation, f"Engineer's Instruction {reference}", told, days)
        return variation

    # Said on site, with nothing in writing yet.
    add("Door hardware, Building B", "", 1, in_writing=False, description="The Engineer asked for heavier door closers on Building B while walking the site.")

    # The Engineer agreed less than was asked for: accept it, price it again, or claim the rest.
    rooftop = add("Rooftop plant move", "EI-038", 47, "Move the rooftop plant to the north side of Building C.")
    variations.record_price(user, rooftop, ago(44), "310000", 9)
    record(rooftop, "EI-038, our assessment", "We assess this change at AED 205,000, with no extension of time.", 2)
    variations.record_answer(user, rooftop, "less", ago(2), "205000", 0)

    # The rest of this one is already being claimed, with its notice sent.
    screens = add("Balcony screens", "EI-026", 80, "Change the balcony screens to laminated glass.")
    variations.record_price(user, screens, ago(74), "188000", 5)
    variations.record_answer(user, screens, "less", ago(20), "150000", 0)
    sending.mark_sent(user, project, kind=SentRecord.Kind.NOTICE, title="Notice: balcony screens", sent_on=ago(70), event=screens.event)
    issues.confirm_aware(user, variations.claim(user, screens), ago(80))

    # Agreed, so the next monthly statement asks whether to include it.
    doors = add("Extra fire doors", "EI-035", 60, "Add two fire doors on Level 1 of Building A.")
    variations.record_price(user, doors, ago(52), "76000", 0)
    variations.record_answer(user, doors, "agreed", ago(30))

    # You think it's a change, and nobody has said so. Its notice comes first.
    lobby = add("Thicker lobby stone", "", 4, began="noticed", description="The new detail shows 40 mm stone in the lobby. The contract drawings show 20 mm.")
    record(lobby, "Lobby stone detail", "The revised detail shows 40 mm stone, and the contract drawings show 20 mm.", 4)

    # They want a proposal before ordering anything, and one has already gone out.
    garden = add("Roof garden", "", 5, began="requested", description="They're thinking about a garden on the roof of Building C, and want a price first.")
    record(garden, "Roof garden, request for a proposal", "Before we decide, please send a proposal for a roof garden on Building C.", 5)
    meters = add("Smart meters", "", 22, began="requested", description="Smart meters in place of the standard ones.")
    variations.record_price(user, meters, ago(13), "145000", 4)

    # Proposal, order, and now it's part of the contract.
    planters = add("Podium planters", "", 58, began="requested", description="Six more planters on the podium.")
    variations.record_price(user, planters, ago(50), "310000", 6)
    record(planters, "Variation Order VO-07: podium planters", "Variation Order VO-07 adds six planters for AED 310,000 and 6 additional days.", 36)
    variations.record_order(user, planters, ago(36), "VO-07", "310000", 6)

    # The answer to a question changes the work, so a card asks whether it's now a variation.
    doors3 = services.create_event(user, project, title=TITLES[0], type="information_delay", occurred_on=ago(12), description="The drawings show timber doors at Level 3 and the specification asks for steel.")
    question = services.create_manual_item(user, project, "Level 3 doors don't match", "Drawing A-204 shows timber doors at Level 3, but the specification asks for steel. Which is right?", ago(12))
    reply = services.create_manual_item(user, project, "Answer on the Level 3 doors", "Please change the Level 3 doors to steel, as the specification says.", ago(1))
    for item in (question, reply):
        services.file_item(user, item, [doors3])
    suggestions.propose(doors3, T.TYPE_CHANGE, sources=[{"item_id": str(reply.pk), "quote": "Please change the Level 3 doors to steel"}], payload={"to": "variation"}, key="variation",
                        reason="The answer changes the doors you priced, so it's a change to the work.")

    # Two questions about records that look like a step.
    lighting = add("Basement lighting", "EI-041", 16, "Change the basement lighting to motion sensors.")
    proposal = record(lighting, "Price for EI-041, basement lighting", "Our price for EI-041 is AED 42,500, with 3 additional days.", 6)
    suggestions.propose(lighting.event, T.VARIATION_PRICED, sources=[{"item_id": str(proposal.pk), "quote": "Our price for EI-041 is AED 42,500"}],
                        reason="You sent this, and its subject mentions a price or a proposal.")
    handrail = add("Handrail finish", "EI-036", 24, "Change the stair handrails to stainless steel.")
    variations.record_price(user, handrail, ago(19), "64000", 2)
    reply = record(handrail, "EI-036 handrail finish", "We agree your price of AED 64,000 for EI-036 and 2 additional days.", 3)
    suggestions.propose(handrail.event, T.VARIATION_ANSWERED, sources=[{"item_id": str(reply.pk), "quote": "We agree your price of AED 64,000 for EI-036"}],
                        reason="It arrived after your price went out, and says something about agreeing it.")
