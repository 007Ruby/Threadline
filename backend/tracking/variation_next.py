"""What's next on a variation. Every step is worked out by code from what's recorded and the contract's own dates.

Steps show as they apply, not in a fixed track: a price can be sent before anything is in writing, and a notice may be
needed at any point until the Engineer agrees. Each due date can explain itself, and each step can be declined.
"""
from django.utils import timezone

from records.models import AISuggestion
from tracking import contract_dates, suggestions, variations
from tracking import why as why_date
from tracking.models import ContractDate, Issue, Variation
from tracking.whats_next import _chase, _loose_due_dates, _question_steps, ago, day, document, item, order

LATE_NOTICE = "The time for giving notice has passed, which can cost you the claim. Send it now, say why it's late, and get advice."


ANSWERS = {AISuggestion.Type.VARIATION_PRICED: "price", AISuggestion.Type.VARIATION_ANSWERED: "reply"}


def variation_ref(variation):
    return {"id": str(variation.pk), "title": variation.title}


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
                   why=why_date.of_variation(variation, "verbal_confirmation"), document="confirmation", progress=document(variation.file, user, "confirmation"),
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
               progress=document(variation.file, user, "price"), **_own(variation, "variation_price", variation.instructed_on, due), **base)


def _reply(variation, user, base):
    sent, due = variations.price(variation), _due(variation, "variation_reply")
    asked = variations.figures(variation, variation.asked_amount, variation.asked_days)
    text = f"{f'You asked for {asked}. ' if asked else ''}It went out {ago(sent.sent_on)}.{_silence(variation.project, 'variation_reply')}"
    chase = _chase(sent, "variation_reply", sent.sent_on, user, due, variation=variation)
    yield item(f"{variation.pk}-reply", "reply", "Follow up on your price?" if chase["reminded"] else "Waiting for the Engineer to agree the price and time", text,
               subject="The Engineer's answer,", short=f"{variation.title}: the Engineer's answer", due=due, holder="engineer", why=why_date.of_variation(variation, "variation_reply"), **chase, **base)


def _protect(variation, base):
    """A notice keeps the right to what isn't agreed yet. It opens an event, where its steps and dates are followed."""
    date = ContractDate.objects.filter(project=variation.project, rule="notice").first()
    if date and date.confirmed and date.state == ContractDate.State.NOT_FOUND and not date.period_days:
        return  # This contract asks for no notice, so none is suggested.
    due, days = _due(variation, "notice"), variation.asked_days
    what = "the extra day" if days == 1 else f"the {days} extra days" if days else "extra time and money"
    if due and due < timezone.localdate():
        text = LATE_NOTICE
    else:
        until = f"If you don't give notice by {day(due)}, you could lose the right to claim." if due else "A notice keeps your right to claim."
        text = f"The Engineer hasn't agreed this yet. {until} It opens an event linked to this variation, and you don't have to claim later."
    yield item(f"{variation.pk}-protect", "protect", f"Protect your right to {what}", text, subject=f"Protect your right to {what},", short=f"{variation.title}: give notice",
               due=due, why=why_date.of_variation(variation, "notice"), document="notice", **base)


def _decide(variation, base):
    asked, agreed = (variations.figures(variation, *pair) for pair in ((variation.asked_amount, variation.asked_days), (variation.agreed_amount, variation.agreed_days)))
    said = f"You asked for {asked}. " if asked else ""
    said += f"They agreed {agreed}." if agreed else "They didn't agree any of it."
    yield item(f"{variation.pk}-decide", "difference", "The Engineer agreed less than you asked for. What now?",
               f"{said} Claiming the rest opens an event linked to this variation, with its records already in it, starting with a notice.",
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
    base, current = {"variation": variation_ref(variation)}, variations.stage(variation)
    if current == "closed":
        return
    cards = suggestions.pending(variation.project, user, variation.file)
    for found in cards:
        data = suggestions.card(found, user)
        yield item(str(found.pk), "card", data["title"], data["reason"], card=data, short=f"{variation.title}: {data['title'][0].lower()}{data['title'][1:]}", **base)
    asked = {ANSWERS.get(found.type) for found in cards}  # A question about an email replaces the step it answers.
    yield from (step for step in _steps(variation, user, base, current) if step["kind"] not in asked)


def _steps(variation, user, base, current):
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
                   "Once the work is done, include it in that month's statement. Payments reminds you when the next one is due.", waiting=True, short=f"{variation.title}: to be paid", **base)
    if current == "finish":
        rest = " The rest goes on in its event." if variations.claimed(variation) else ""
        yield item(f"{variation.pk}-finish", "finish", "Close this variation?", f"There's nothing left to do here.{rest}", short=f"{variation.title}: close it", **base)
    for issue in variation.file.issues.filter(kind=Issue.Kind.QUESTION, outcome="").select_related("event", "rfi").order_by("created_at"):
        for step in _question_steps(issue, user):
            yield {**step, "short": f"{variation.title}: {step['title'][0].lower()}{step['title'][1:]}", **base}
    for step in _loose_due_dates(variation.file, user, set()):
        yield {**step, "short": step["title"], **base}
    rule = _rule_to_check(variation, current)
    if rule:
        yield item(f"rule-{rule}", "contract_date", "", rule=rule, short="", **base)


def for_variation(variation, user):
    """What one variation needs now, most urgent first, with answered questions so they can be reopened."""
    if variation.file.binned_at is not None:
        return {"items": [], "settled": []}
    settled = [{"issue_id": str(i.pk), "label": i.get_outcome_display(), "on": i.settled_on, "kind": i.kind} for i in variation.file.issues.exclude(outcome="").order_by("settled_on")]
    return {"items": sorted(steps(variation, user), key=order), "settled": settled}


def dates(project, user, first, last):
    """Each dated step in the range, for the calendar. Due dates kept as deadlines are already there."""
    for variation in variations.for_filing(project):
        for step in _steps(variation, user, {"variation": variation_ref(variation)}, variations.stage(variation)):
            if step["due_date"] and not step["deadline_id"] and first <= step["due_date"] <= last:
                yield variation, step, step["why"]


def for_variations(project, user):
    """The most urgent thing on each variation that isn't just waiting, most urgent variation first."""
    top = []
    for variation in Variation.objects.filter(project=project, file__binned_at__isnull=True, closed_on__isnull=True).select_related("project", "file", "event"):
        found = [entry for entry in for_variation(variation, user)["items"] if not entry["waiting"] and entry["kind"] != "contract_date"]
        if found:
            top.append({**found[0], "more": len(found) - 1})
    return sorted(top, key=order)
