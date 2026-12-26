"""Practice variations, one at each point: said out loud, waiting for a price, not agreed, claimed, agreed, and two cards.

Each step goes through the same code as the app. The amounts and changes are made up for practice.
"""
from datetime import timedelta

from django.utils import timezone

from records import services
from records.models import AISuggestion
from tracking import moving, suggestions, variations
from tracking.models import SentRecord

T = AISuggestion.Type


def seed(user, project, events):
    today = timezone.localdate()
    ago = lambda days: today - timedelta(days=days)  # noqa: E731

    def record(variation, title, body, days):
        item = services.create_manual_item(user, project, title, body, ago(days))
        services.file_item(user, item, [variation.file])
        return item

    def add(title, reference, days, told="", **more):
        variation = variations.add(user, project, title, reference=reference, instructed_on=ago(days), **more)
        if told:
            record(variation, f"Engineer's Instruction {reference}", told, days)
        return variation

    # EI-044 already has a notice on its own event, so that event stays and the variation links to it.
    podium = moving.track_as_variation(user, events["ei044"])
    variations.change(user, podium, title="Podium waterproofing")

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
    claim = variations.claim(user, screens)
    issue = claim.issues.get()
    issue.notice = SentRecord.objects.create(project=project, event=claim, kind=SentRecord.Kind.NOTICE, title="Notice: balcony screens", sent_on=ago(15), marked_by=user)
    issue.aware_confirmed = True
    issue.save()
    issue.deadlines.filter(contract_rule="notice").update(status="done", status_reason=f"Sent on {ago(15):%d %B %Y}.")

    # Agreed, so the next monthly statement asks whether to include it.
    doors = add("Extra fire doors", "EI-035", 60, "Add two fire doors on Level 1 of Building A.")
    variations.record_price(user, doors, ago(52), "76000", 0)
    variations.record_answer(user, doors, "agreed", ago(30))

    # Two questions about records that look like a step.
    lighting = add("Basement lighting", "EI-041", 16, "Change the basement lighting to motion sensors.")
    proposal = record(lighting, "Price for EI-041, basement lighting", "Our price for EI-041 is AED 42,500, with 3 additional days.", 6)
    suggestions.propose(lighting.file, T.VARIATION_PRICED, sources=[{"item_id": str(proposal.pk), "quote": "Our price for EI-041 is AED 42,500"}],
                        reason="You sent this, and its subject mentions a price or a proposal.")
    handrail = add("Handrail finish", "EI-036", 24, "Change the stair handrails to stainless steel.")
    variations.record_price(user, handrail, ago(19), "64000", 2)
    reply = record(handrail, "EI-036 handrail finish", "We agree your price of AED 64,000 for EI-036 and 2 additional days.", 3)
    suggestions.propose(handrail.file, T.VARIATION_ANSWERED, sources=[{"item_id": str(reply.pk), "quote": "We agree your price of AED 64,000 for EI-036"}],
                        reason="It arrived after your price went out, and says something about agreeing it.")
