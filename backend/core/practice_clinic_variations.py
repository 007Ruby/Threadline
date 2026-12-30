"""One variation at each step the first practice project doesn't already show, and two emails still to sort."""
from datetime import datetime, time, timezone as dt_timezone

from core.practice_drafts import draft
from records import services
from records.models import AISuggestion, EmailDetail, Item
from records.references import refresh_references
from tracking import issues, sending, variations
from tracking.models import SentRecord

ENGINEER = "Omar Saleh, Resident Engineer <o.saleh@dune.example>"


def seed(user, project, ago, paid, part, mailbox):
    def add(title, reference, days, **more):
        return variations.add(user, project, title, reference=reference, instructed_on=ago(days), **more)

    def priced(title, reference, days, amount, extra, sent, **more):
        variation = add(title, reference, days, **more)
        variations.record_price(user, variation, ago(sent), amount, extra)
        return variation

    # Told verbally and confirmed by you, with no written instruction back yet. No notice needed.
    desk = add("Reception desk height", "", 9, in_writing=False, description="The Engineer asked for a lower reception desk while on site.")
    sending.mark_sent(user, project, kind=SentRecord.Kind.CONFIRMATION, title="Confirming your instruction: reception desk height", sent_on=ago(7), event=desk.event)
    services.update_event(user, desk.event, notice_not_needed=True)

    # Your price: being written, and published but not sent.
    lights = add("Waiting room lights", "SI-11", 6)
    draft(user, lights.event, "price", "Price and time: waiting room lights", "Our price for SI-11 is AED 18,000, with no extra time.")
    shelves = add("Pharmacy shelving", "SI-10", 10)
    draft(user, shelves.event, "price", "Price and time: pharmacy shelving", "Our price for SI-10 is AED 34,000, with 2 extra days.", published=True)

    # The Engineer's answer is late. A question about it is waiting too, and you added a due date of your own.
    theatre = priced("Theatre lighting", "SI-08", 27, "96000", 4, 24)
    sending.mark_sent(user, project, kind=SentRecord.Kind.RFI, title="RFI-06: theatre light fittings", sent_on=ago(12), event=theatre.event)
    services.add_deadline(user, theatre.event, action="Order the light fittings", start_date=ago(0), period_days=10)
    # Not late, but you asked to be reminded today. It needs no extra time, so no notice is suggested.
    kitchen = priced("Staff kitchen layout", "SI-09", 12, "22000", 0, 8)
    sending.remind(user, variations.price(kitchen), ago(0))

    # Waiting for an answer, with its notice started and not sent yet.
    ladder = priced("Roof access ladder", "SI-07", 15, "41000", 5, 11)
    issues.start(user, ladder.event, "notice")

    # None of it agreed; less agreed and accepted; and only time agreed, so there's nothing left to do.
    shade = priced("Car park shade", "SI-05", 50, "120000", 8, 45)
    variations.record_answer(user, shade, "less", ago(6))
    floor = priced("Corridor floor colour", "SI-04", 60, "52000", 3, 55)
    variations.record_answer(user, floor, "less", ago(30), "47000", 0)
    variations.accept_rest(user, floor, True)
    door = priced("Night access door", "SI-06", 40, "", 2, 36)
    variations.record_answer(user, door, "agreed", ago(18))

    # Agreed, and half built: part of its money was in an IPA already sent, so the next one asks about the rest.
    canteen = priced("Staff canteen fit-out", "SI-19", 95, "64000", 6, 90)
    variations.record_answer(user, canteen, "agreed", ago(80))
    variations.ask_for(user, part, canteen, True, part=True)

    # The other things the Engineer can say: it isn't a variation, it isn't going ahead, or they're still talking.
    sockets = priced("Consulting room sockets", "SI-13", 20, "27000", 3, 16)
    variations.record_answer(user, sockets, "not_variation", ago(5))
    ramp = add("Second entrance ramp", "SI-14", 18)
    variations.record_answer(user, ramp, "cancelled", ago(4))
    blinds = priced("Window blinds", "SI-15", 14, "19000", 2, 10)
    variations.record_answer(user, blinds, "discussing", ago(3))
    variations.record_answer(user, blinds, "other", ago(2), note="They want to see a sample before they decide.")
    # Both of those answers, dealt with: one is being claimed, and the other cost nothing.
    paint = priced("Wall paint upgrade", "SI-16", 34, "31000", 4, 30)
    variations.record_answer(user, paint, "not_variation", ago(21))
    variations.claim(user, paint)
    canopy = add("Entrance canopy", "SI-17", 26)
    variations.record_answer(user, canopy, "cancelled", ago(19))
    variations.accept_rest(user, canopy, True)

    # What a variation order can do: give less than you asked, or order the work before its price is agreed.
    mirror = priced("Corridor mirrors", "", 24, "26000", 3, 18, began="requested")
    variations.record_order(user, mirror, ago(6), "VO-31", "20000", 1)
    lamps = add("Bedside lamps", "", 26, began="noticed", description="The room layout shows lamps that aren't in the contract drawings.")
    variations.record_price(user, lamps, ago(20), "17000", 0)
    variations.record_answer(user, lamps, "agreed", ago(8))
    urgent = add("Emergency exit signs", "SI-18", 7)
    variations.record_order(user, urgent, ago(5), "VO-32")
    changed = priced("Garden benches", "", 21, "14000", 2, 15, began="requested")
    variations.record_answer(user, changed, "revise", ago(4))

    # Finished: its money was in a paid month's IPA. And one moved to the Bin.
    signs = priced("Building signs", "SI-01", 330, "15000", 0, 325)
    variations.record_answer(user, signs, "agreed", ago(320))
    variations.ask_for(user, paid, signs, True)
    services.update_event(user, signs.event, status="closed")
    services.bin_event(user, add("Old store room door", "SI-02", 70).event)

    # Emails nobody has sorted: a new variation the AI spotted, and one that could be for either project.
    told = _email(user, project, mailbox, "Site Instruction SI-12: hand wash basins", "Please move the hand wash basins in rooms 4 to 7 to the window side.", ago(1))
    AISuggestion.objects.create(project=project, item=told, type=AISuggestion.Type.NEW_EVENT, reason="It tells you to change the agreed work.", payload={
        "title": "Hand wash basins moved", "description": "The basins in rooms 4 to 7 move to the window side.", "occurred_on": ago(1).isoformat(), "type": "variation", "type_quote": "Please move the hand wash basins", "in_writing": True,
    })
    unsure = _email(user, project, mailbox, "Access on Thursday", "Can your team give us access on Thursday morning?", ago(0))
    unsure.project_unsure = True
    unsure.save(update_fields=["project_unsure"])


def _email(user, project, mailbox, subject, body, on):
    item = Item.objects.create(project=project, owner=user, type=Item.Type.EMAIL, title=subject, body=body, occurred_at=datetime.combine(on, time(4), tzinfo=dt_timezone.utc))
    EmailDetail.objects.create(item=item, mailbox=mailbox, graph_message_id=f"clinic-{item.pk}", internet_message_id=f"clinic-{item.pk}@dune.example",
                               direction=EmailDetail.Direction.RECEIVED, from_to_cc={"from": ENGINEER, "to": [mailbox.address]})
    refresh_references(item)
    return item
