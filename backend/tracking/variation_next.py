"""What a variation adds to its event's What's next. Each step is worked out from what's recorded and the contract's dates.

Its notice, claim and questions are the event's own steps (tracking/event_next.py and whats_next.py). Steps show as they
apply, not in a fixed track: a price can be sent before anything is in writing. Each due date can explain itself, and each step can be declined.
"""
from records.models import AISuggestion
from tracking import contract_dates, event_next, variations
from tracking import why as why_date
from tracking.models import ContractDate
from tracking.whats_next import _chase, ago, day, document, item

ANSWERS = {AISuggestion.Type.VARIATION_PRICED: "price", AISuggestion.Type.VARIATION_ANSWERED: "reply", AISuggestion.Type.IN_WRITING: "instruction"}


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


EARLY = "Starting before it arrives may risk time or money."
HOLD = f"No variation order yet. {EARLY}"


def _accepted(variation, user, base):
    """You think it's a change, and they haven't said. A follow-up can chase the notice that told them."""
    issue, talking = variations.notice(variation), variations.discussed(variation)
    sent = issue.notice if issue is not None and issue.notice_id else None
    chase = _chase(sent, "engineer_reply", sent.sent_on, user, None, variation=variation) if sent else {"waiting": False}
    text = f"Your notice went out {ago(sent.sent_on)}." if sent else "Tell them you think it's a change. Your notice does that."
    if talking:
        text = f"They said on {day(talking)} that it's still being discussed. Your dates for a notice and a claim keep running."
    yield item(f"{variation.pk}-accepted", "accepted", "Do they accept it's a variation?", text, short=f"{variation.title}: is it accepted?", holder="engineer" if sent else None, **chase, **base)


def _order(variation, base):
    agreed = variations.figures(variation, variation.agreed_amount, variation.agreed_days)
    yield item(f"{variation.pk}-order", "order", "Ask for the variation order", f"They agreed {agreed}, but the variation order hasn't arrived. The contract only changes once it does.{' ' + EARLY if variations.on_hold(variation) else ''}",
               short=f"{variation.title}: get the variation order", **base)


def _price(variation, user, base):
    due, proposal = _due(variation, "variation_price"), variation.proposal_asked_on and not variation.ordered_on
    title, text = "Send your price and time", "Say what the change costs and how many extra days it needs, so the Engineer can agree it."
    if variation.ordered_on:
        text = f"{variation.order_number or 'The variation order'} lets you start, but its price isn't agreed yet. {text}"
    elif variation.changes_asked_on:
        title, text = "Send a changed proposal", f"They asked for changes on {day(variation.changes_asked_on)}. {HOLD}"
    elif proposal:
        title, text = "Send your proposal", f"Say what the work is, its price and the extra days it needs. {HOLD}"
    yield item(f"{variation.pk}-price", "price", title, f"{text}{_silence(variation.project, 'variation_price')}",
               subject=f"{'Your proposal' if proposal else 'Your price and time'},", short=f"{variation.title}: send your {'proposal' if proposal else 'price'}", due=due, why=why_date.of_variation(variation, "variation_price"), document="price",
               progress=document(variation.event, user, "price"), **_own(variation, "variation_price", variation.instructed_on, due), **base)


def _reply(variation, user, base):
    sent, due = variations.price(variation), _due(variation, "variation_reply")
    asked = variations.figures(variation, variation.asked_amount, variation.asked_days)
    text = f"{f'You asked for {asked}. ' if asked else ''}It went out {ago(sent.sent_on)}.{_silence(variation.project, 'variation_reply')}"
    talking = variations.discussed(variation)
    if talking:
        text = f"{f'You asked for {asked}. ' if asked else ''}They said on {day(talking)} that it's still being discussed. Your dates for a notice and a claim keep running."
    if variations.on_hold(variation):
        text += f" {HOLD}"
    chase = _chase(sent, "variation_reply", sent.sent_on, user, due, variation=variation)
    yield item(f"{variation.pk}-reply", "reply", "Follow up on your price?" if chase["reminded"] else "Still agreeing the price and time" if talking else "Waiting for the variation order" if variations.on_hold(variation) else "Waiting for the Engineer to agree the price and time", text, talking=bool(talking),
               subject="The Engineer's answer,", short=f"{variation.title}: the Engineer's answer", due=due, holder="engineer", why=why_date.of_variation(variation, "variation_reply"), **chase, **base)


def _decide(variation, base):
    """The Engineer's answer leaves something for you to choose. Each answer asks its own question."""
    starts = "Your notice has gone out, so the full claim comes next." if (issue := variations.notice(variation)) and issue.notice_id else "Claiming starts with a notice."
    if variation.answer == "not_variation":
        yield item(f"{variation.pk}-decide", "not_variation", "The Engineer says this isn't a variation. What now?",
                   f"If they still want the work done, you can do it and claim what it costs. {starts}", short=f"{variation.title}: not accepted as a variation", **base)
        return
    if variation.answer == "cancelled":
        yield item(f"{variation.pk}-decide", "cancelled", "The change isn't going ahead. Did it already cost you time or money?",
                   f"Such as work you'd started, materials you'd ordered, or time you lost. {starts}", short=f"{variation.title}: not going ahead", **base)
        return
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
    wanted = {"verbal": ["verbal_confirmation"], "price": ["variation_price"], "answer": ["variation_reply"]}.get(current, [])
    if event_next.notice_needed(variation.event) and not contract_dates.is_confirmed(variation.project, "notice"):
        return None  # The notice's own period is asked first, as a missing one can cost the claim.
    dates = {date.rule: date for date in ContractDate.objects.filter(project=variation.project, rule__in=wanted)}
    for rule in wanted:
        date = dates.get(rule)
        if date and not date.confirmed and date.suggested:
            return rule
    return None


def steps(variation, user):
    """Each one names a short form too, for the calendar."""
    base, current = {}, variations.stage(variation)
    if current == "closed":
        return
    if not variation.in_writing and not variation.answer and not variation.proposal_asked_on:
        yield from _verbal(variation, user, base)
    if current == "accepted":
        yield from _accepted(variation, user, base)
    if variations.order_awaited(variation):
        yield from _order(variation, base)
    if current in ("verbal", "price"):
        yield from _price(variation, user, base)
    if current == "answer":
        yield from _reply(variation, user, base)
    if current == "decide":
        yield from _decide(variation, base)
    if current == "statement":
        before, money = _part_asked(variation), variations.figures(variation, variation.agreed_amount, None)
        yield item(f"{variation.pk}-money", "in_payments", f"The rest of the {money} is still to ask for" if before else f"{money} to be paid with a month's work",
                   f"{before}{'As more of the work is done' if before else 'Once the work is done'}, include it in that month's IPA. Payments reminds you when the next one is due.", waiting=True, **base)
    rule = _rule_to_check(variation, current)
    if rule:
        yield item(f"rule-{rule}", "contract_date", "", rule=rule, **base)


def _part_asked(variation):
    months = [f"{payment.month:%B %Y}" for payment in variations.parts(variation)]
    return f"Part of it was in the {' and '.join(months)} IPA{'s' if len(months) > 1 else ''}. " if months else ""


def dates(project, user, first, last):
    """Each dated step in the range, for the calendar. Due dates kept as deadlines are already there."""
    for variation in variations.for_filing(project):
        for step in steps(variation, user):
            if step["due_date"] and not step["deadline_id"] and first <= step["due_date"] <= last:
                yield variation, step, step["why"]
