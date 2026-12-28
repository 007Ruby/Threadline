"""What a variation adds to its event's What's next. Each step is worked out from what's recorded and the contract's dates.

Its notice, claim and questions are the event's own steps (tracking/whats_next.py). Steps show as they apply, not in a fixed track: a price can be sent before anything is in writing, and a notice may be
needed at any point until the Engineer agrees. Each due date can explain itself, and each step can be declined.
"""
from django.utils import timezone

from records.models import AISuggestion
from tracking import contract_dates, variations
from tracking import why as why_date
from tracking.models import ContractDate
from tracking.whats_next import _chase, ago, day, document, item

LATE_NOTICE = "The time for giving notice has passed, which can cost you the claim. Send it now, say why it's late, and get advice."


ANSWERS = {AISuggestion.Type.VARIATION_PRICED: "price", AISuggestion.Type.VARIATION_ANSWERED: "reply"}


def _due(variation, rule):
    return (variations.explain(variation, rule) or {}).get("due")


def _own(variation, rule, start, due):
    """Someone's own target, when the contract gives no number of days."""
    target = None if due else contract_dates.target_for(variation.project, rule, start)
    return {"target": target, "target_why": why_date.of_target(variation.project, rule, start, target, variation=variation) if target else None}


def _silence(project, rule):
    """Said only once someone has confirmed that the contract gives no time for it."""
    date = ContractDate.objects.filter(project=project, rule=rule).first()
    return " Your contract gives no fixed time for this." if date and date.confirmed and date.state != ContractDate.State.PERIOD else ""


def _verbal(variation, user, base):
    sent, told = variations.confirmation(variation), variation.instructed_on
    if sent is None:
        due = _due(variation, "verbal_confirmation")
        on = f" on {day(told)}" if told else ""
        yield item(f"{variation.pk}-verbal", "instruction", "Get this instruction in writing",
                   f"You were told to make this change{on}, and there's no written instruction. Without one, it's hard to be paid for it.{_silence(variation.project, 'verbal_confirmation')}",
                   subject="Confirm this instruction in writing,", short=f"{variation.title}: get it in writing", due=due,
                   why=why_date.of_variation(variation, "verbal_confirmation"), document="confirmation", progress=document(variation.event, user, "confirmation"),
                   **_own(variation, "verbal_confirmation", told, due), **base)
        return
    chase = _chase(sent, "verbal_confirmation", sent.sent_on, user, None, variation=variation)
    yield item(f"{variation.pk}-verbal", "instruction", "Follow up on the written instruction?" if chase["reminded"] else "Waiting for the written instruction",
               f"You confirmed what you were told {ago(sent.sent_on)}. Keep that letter: it's your record if they never reply.",
               short=f"{variation.title}: written instruction", holder="engineer", **chase, **base)


def _price(variation, user, base):
    due = _due(variation, "variation_price")
    yield item(f"{variation.pk}-price", "price", "Send your price and time", f"Say what the change costs and how many extra days it needs, so the Engineer can agree it.{_silence(variation.project, 'variation_price')}",
               subject="Your price and time,", short=f"{variation.title}: send your price", due=due, why=why_date.of_variation(variation, "variation_price"), document="price",
               progress=document(variation.event, user, "price"), **_own(variation, "variation_price", variation.instructed_on, due), **base)


def _reply(variation, user, base):
    sent, due = variations.price(variation), _due(variation, "variation_reply")
    asked = variations.figures(variation, variation.asked_amount, variation.asked_days)
    text = f"{f'You asked for {asked}. ' if asked else ''}It went out {ago(sent.sent_on)}.{_silence(variation.project, 'variation_reply')}"
    chase = _chase(sent, "variation_reply", sent.sent_on, user, due, variation=variation)
    yield item(f"{variation.pk}-reply", "reply", "Follow up on your price?" if chase["reminded"] else "Waiting for the Engineer to agree the price and time", text,
               subject="The Engineer's answer,", short=f"{variation.title}: the Engineer's answer", due=due, holder="engineer", why=why_date.of_variation(variation, "variation_reply"), **chase, **base)


def _protect(variation, base):
    """A notice keeps the right to what isn't agreed yet, while the two sides are still talking."""
    date = ContractDate.objects.filter(project=variation.project, rule="notice").first()
    if date and date.confirmed and date.state == ContractDate.State.NOT_FOUND and not date.period_days:
        return  # This contract asks for no notice, so none is suggested.
    due, days = _due(variation, "notice"), variation.asked_days
    what = "the extra day" if days == 1 else f"the {days} extra days" if days else "extra time and money"
    if due and due < timezone.localdate():
        text = LATE_NOTICE
    else:
        until = f"If you don't give notice by {day(due)}, you could lose the right to claim." if due else "A notice keeps your right to claim."
        text = f"The Engineer hasn't agreed this yet. {until} You don't have to claim later."
    yield item(f"{variation.pk}-protect", "protect", f"Protect your right to {what}", text, subject=f"Protect your right to {what},", short=f"{variation.title}: give notice",
               due=due, why=why_date.of_variation(variation, "notice"), document="notice", **base)


def _decide(variation, base):
    asked, agreed = (variations.figures(variation, *pair) for pair in ((variation.asked_amount, variation.asked_days), (variation.agreed_amount, variation.agreed_days)))
    said = f"You asked for {asked}. " if asked else ""
    issue = variations.notice(variation)
    sent = issue is not None and issue.notice_id is not None
    said += f"They agreed {agreed}." if agreed else "They didn't agree any of it."
    yield item(f"{variation.pk}-decide", "difference", "The Engineer agreed less than you asked for. What now?",
               f"{said} {'Your notice has gone out, so the full claim comes next if you claim the rest.' if sent else 'Claiming the rest starts with a notice.'}",
               short=f"{variation.title}: not agreed", paid_anyway=str(variation.agreed_amount) if variations.owed(variation) else None, **base)


def _rule_to_check(variation, current):
    """The one contract date the step at hand relies on that nobody has accepted, so it's asked where it's needed."""
    wanted = (["notice"] if variations.unanswered_notice(variation) else []) + {"verbal": ["verbal_confirmation"], "price": ["variation_price"], "answer": ["variation_reply"]}.get(current, [])
    dates = {date.rule: date for date in ContractDate.objects.filter(project=variation.project, rule__in=wanted)}
    for rule in wanted:
        date = dates.get(rule)
        # A missing notice period always asks, as it can cost the claim. The others only when the contract was read.
        if not (date and date.confirmed) and (rule == "notice" or (date and date.suggested)):
            return rule
    return None


def steps(variation, user):
    """Each one names a short form too, for the calendar."""
    base, current = {}, variations.stage(variation)
    if current == "closed":
        return
    if not variation.in_writing and not variation.answer:
        yield from _verbal(variation, user, base)
    if current in ("verbal", "price"):
        yield from _price(variation, user, base)
    if current == "answer":
        yield from _reply(variation, user, base)
    if variations.unanswered_notice(variation):
        yield from _protect(variation, base)
    if current == "decide":
        yield from _decide(variation, base)
    if current == "statement":
        yield item(f"{variation.pk}-money", "in_payments", f"{variations.figures(variation, variation.agreed_amount, None)} to be paid with a month's work",
                   "Once the work is done, include it in that month's statement. Payments reminds you when the next one is due.", waiting=True, **base)
    rule = _rule_to_check(variation, current)
    if rule:
        yield item(f"rule-{rule}", "contract_date", "", rule=rule, **base)


def dates(project, user, first, last):
    """Each dated step in the range, for the calendar. Due dates kept as deadlines are already there."""
    for variation in variations.for_filing(project):
        for step in steps(variation, user):
            if step["due_date"] and not step["deadline_id"] and first <= step["due_date"] <= last:
                yield variation, step, step["why"]
