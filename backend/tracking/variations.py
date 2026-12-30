"""Variations: a change to the work, from being told to make it to asking for the money in an IPA.

Each step is something a person records or accepts, and any of them can be corrected. Due dates come only from the
contract's own confirmed periods. Nothing here calls the AI.
"""
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from audit.services import record_audit
from core import confirm
from records.models import Event
from records.references import find_references
from records.services import create_event, update_event
from tracking import guards, contract_dates, issues, payments
from tracking.models import Issue, Milestone, Payment, SentRecord, Variation

Answer = Variation.Answer
NOT_AGREED = (Answer.LESS, Answer.NOT_VARIATION, Answer.CANCELLED)  # Each may leave something to claim.
MILESTONE = {Answer.AGREED: "variation_agreed", Answer.LESS: "variation_less", Answer.NOT_VARIATION: "variation_refused", Answer.CANCELLED: "variation_cancelled"}
# Two answers that settle nothing: they're kept on the trail, and the wait goes on.
DISCUSSING, SOMETHING_ELSE = "discussing", "other"
# They want a proposal, want one changed, or have ordered the work. Each has its own date, and an order can carry the price too.
PROPOSAL, REVISE, ORDER = "proposal", "revise", "order"
CHANGEABLE = ("title", "reference", "description", "instructed_on")
ON_THE_EVENT = ("title", "description")
# What each rule usually counts from, for a contract date saved without saying.
USUAL_START = {"verbal_confirmation": "instructed", "variation_price": "instructed", "variation_reply": "price_sent", "notice": "aware"}
MAX_DAYS = 3650
NUMBERED = ("EI-", "SI-", "VO-", "VOR-")  # How letters number a change.


def price(variation):
    """The latest price and time sent for it, or None. An earlier one stays on the trail."""
    return variation.event.sent_records.filter(kind=SentRecord.Kind.PRICE).order_by("-sent_on", "-created_at").first()


def confirmation(variation):
    """Your letter confirming what you were told to do, when there was no written instruction."""
    return variation.event.sent_records.filter(kind=SentRecord.Kind.CONFIRMATION).order_by("-sent_on").first()


def of(event):
    """The variation an event is, or None. One whose type was changed keeps its details, but isn't followed as one."""
    if event.type != Event.Type.VARIATION:
        return None
    return Variation.objects.filter(event=event).select_related("event", "project", "asked_for_in").first()


def notice(variation):
    """The event's notice, open or settled, or None while there isn't one."""
    return variation.event.issues.filter(kind=Issue.Kind.NOTICE).order_by("created_at").last()


def claimed(variation):
    """Whether what isn't agreed is being claimed, or already was. A notice on its own only keeps the right to."""
    return variation.event.issues.filter(kind=Issue.Kind.NOTICE).filter(Q(wants_claim=True) | Q(detailed_claim__isnull=False)).exists()


def starts(variation):
    """The dates a period can count from. Being told to make a change is when you became aware of what it costs you."""
    sent = price(variation)
    return {"instructed": variation.instructed_on, "aware": issues.first_aware(variation.event), "price_sent": sent.sent_on if sent else None}


def ordered(variation):
    """Whether something in writing makes it part of the work: a variation order, or the written instruction it began with."""
    return variation.ordered_on is not None or (variation.began == Variation.Began.INSTRUCTED and variation.in_writing)


def on_hold(variation):
    """Whether the work waits for an order. They asked for a proposal, so starting before it's ordered risks not being paid."""
    return bool(variation.proposal_asked_on) and variation.ordered_on is None and variation.answer not in (Answer.CANCELLED, Answer.NOT_VARIATION)


def order_awaited(variation):
    """They agreed something, but nothing orders it yet, so the contract hasn't changed."""
    return variation.answer in (Answer.AGREED, Answer.LESS) and bool(variation.agreed_amount or variation.agreed_days) and not ordered(variation)


def explain(variation, rule):
    """How a due date on it is worked out, or None while it has none."""
    return contract_dates.count(variation.project, rule, starts(variation), USUAL_START[rule])


def stage(variation):
    """What it's waiting for. Steps can happen in any order, so each is judged on what's recorded, not the one before."""
    if variation.event.status == Event.Status.CLOSED:
        return "closed"
    if variation.answer in NOT_AGREED and not variation.rest_accepted and not claimed(variation):
        return "decide"
    if variation.answer:
        return "statement" if owed(variation) and variation.asked_for_in_id is None else "finish"
    if price(variation) is not None and variation.changes_asked_on is None:
        return "answer"
    if variation.began == Variation.Began.NOTICED and not (variation.proposal_asked_on or variation.ordered_on):
        return "accepted"  # Whether they accept that it's a change at all.
    return "price" if variation.in_writing or variation.proposal_asked_on else "verbal"


def discussed(variation):
    """The day the Engineer last said the price or time is still being discussed, unless a newer price went out."""
    found = variation.event.milestones.filter(kind="variation_discussing", undone_at__isnull=True).order_by("-on_date").first()
    sent = price(variation)
    return found.on_date if found and not (sent and sent.sent_on > found.on_date) else None


def owed(variation):
    """Money the Engineer agreed, which is only paid once an IPA asks for it."""
    return variation.agreed_amount if variation.answer and variation.agreed_amount else payments.ZERO


def status(variation):
    """One plain phrase for the list. Worked out, never typed."""
    current = stage(variation)
    if current == "closed":
        return "Closed"
    if variation.answer in NOT_AGREED and not variation.rest_accepted:
        return variation.get_answer_display() + (", and claimed" if claimed(variation) else "")
    if variation.answer in (Answer.NOT_VARIATION, Answer.CANCELLED):
        return f"{variation.get_answer_display()}, nothing to claim"
    if current in ("answer", "accepted") and discussed(variation):
        return "Still being discussed"
    if current == "price" and variation.ordered_on:
        return "Ordered, price not agreed yet"
    if current == "price" and variation.changes_asked_on:
        return "They want changes to your proposal"
    if current == "price" and variation.proposal_asked_on:
        return "Proposal not sent"
    if current == "answer" and variation.proposal_asked_on and not variation.ordered_on:
        return "Proposal sent, waiting for an order"
    if order_awaited(variation):
        return "Agreed, no variation order yet"
    return {
        "accepted": "Waiting to hear if they accept it", "verbal": "Not in writing yet", "price": "Price not sent", "answer": "With the Engineer, to agree the price and time",
        "statement": "Agreed, to be paid with a month's work", "finish": "Agreed",
    }[current]


def unanswered_notice(variation):
    """Whether a notice may still be needed: nothing's agreed, and nobody said it costs no time."""
    if variation.began == Variation.Began.REQUESTED and not (variation.ordered_on or variation.answer):
        return False  # They asked first, and nothing has been ordered, so there's nothing to protect yet.
    return not (variation.answer == Answer.AGREED or variation.rest_accepted or variation.event.status == Event.Status.CLOSED
                or variation.asked_days == 0 or notice(variation))


# Recording ---------------------------------------------------------------------------------------------------------

def _days(value, field):
    if value in (None, ""):
        return None
    if isinstance(value, bool) or not str(value).isdigit() or int(value) > MAX_DAYS:
        raise ValidationError({field: "Enter a whole number of days."})
    return int(value)


def _amount(value, field):
    return None if value in (None, "") else payments._amount(value, field)


def _milestone(actor, variation, kinds, kind=None, on=None):
    """Put one milestone on the trail in place of any other of these kinds."""
    Milestone.objects.filter(event=variation.event, kind__in=kinds, undone_at__isnull=True).update(undone_at=timezone.now())
    if kind and on:
        Milestone.objects.create(project=variation.project, event=variation.event, kind=kind, on_date=on, added_by=actor)


def _save(actor, variation, action, **details):
    variation.save()
    record_audit(actor, f"variation.{action}", variation, **{key: str(value) for key, value in details.items()})
    return variation


def add(actor, project, title, description="", **change):
    """A new event for a change to the work, with what's known about it."""
    title = str(title or "").strip()
    if not title:
        raise ValidationError({"title": "Give the change a short name."})
    event = create_event(actor, project, title=title[:300], description=str(description or "").strip(), type=Event.Type.VARIATION, change=change)
    return event.variation


@transaction.atomic
def attach(actor, event, reference="", instructed_on=None, in_writing=True, began=Variation.Began.INSTRUCTED):
    """Start following an event as a variation, or pick up where it was left. One only said out loud is dated on the trail."""
    existing = Variation.objects.filter(event=event).first()
    if existing is not None:
        return existing
    named = [ref for ref in find_references(event.title) if ref.startswith(NUMBERED)]
    if began not in Variation.Began.values:
        raise ValidationError({"began": "Say how it began."})
    in_writing = in_writing or began != Variation.Began.INSTRUCTED  # Only something you were told can be missing in writing.
    day = instructed_on or event.occurred_on or issues.earliest_record_date(event)
    variation = Variation.objects.create(
        began=began, proposal_asked_on=(day or timezone.localdate()) if began == Variation.Began.REQUESTED else None,
        project=event.project, event=event, reference=(str(reference or "").strip() or (named[0] if named else ""))[:50],
        instructed_on=day, in_writing=in_writing,
    )
    if began == Variation.Began.REQUESTED:
        _milestone(actor, variation, ["proposal_asked"], "proposal_asked", variation.proposal_asked_on)
    if not in_writing:
        _milestone(actor, variation, ["instructed"], "instructed", variation.instructed_on)
    record_audit(actor, "variation.created", variation, company=event.project.company, in_writing=in_writing)
    return variation


@transaction.atomic
def change(actor, variation, **fields):
    """Correct what it's called or when you were told. Due dates counted from that day follow."""
    if not set(fields) <= set(CHANGEABLE):
        raise ValidationError({"detail": "This can't be changed here."})
    if not str(fields.get("title", variation.title)).strip():
        raise ValidationError({"title": "Give the change a short name."})
    words = {key: fields.pop(key) for key in ON_THE_EVENT if key in fields}
    if words:
        update_event(actor, variation.event, **words)
    before = {key: str(getattr(variation, key)) for key in fields}
    for key, value in fields.items():
        setattr(variation, key, value)
    if not variation.in_writing:
        _milestone(actor, variation, ["instructed"], "instructed", variation.instructed_on)
    return _save(actor, variation, "changed", before=before, after={key: str(getattr(variation, key)) for key in fields})


@transaction.atomic
def set_in_writing(actor, variation, in_writing):
    """There's a written instruction now, or there isn't after all. The day you were told doesn't change."""
    variation.in_writing = in_writing
    return _save(actor, variation, "in_writing", in_writing=in_writing)


def keep(actor, variation, item):
    """File the email behind a step here, beside anywhere it's already filed. Only its owner decides where it goes."""
    from records import services

    if item is None or item.owner_id != actor.pk:
        return
    here = [link.event for link in item.event_links.filter(unlinked_at__isnull=True).select_related("event").order_by("linked_at")]
    if variation.event not in here:
        services.file_item(actor, item, [*here, variation.event])


@transaction.atomic
def record_price(actor, variation, sent_on, amount=None, days=None, item=None, publication=None):
    """Your price and time went out. After an answer you didn't accept, this is a new price and the answer is awaited again."""
    from tracking.sending import mark_sent

    keep(actor, variation, item)
    title = publication.title if publication else item.title if item else f"Price and time: {variation.title}"
    sent = mark_sent(actor, variation.project, kind=SentRecord.Kind.PRICE, title=title, sent_on=sent_on, event=variation.event,
                     item=item, publication=publication)
    variation.refresh_from_db()  # Marking it sent may have cleared an old answer.
    variation.asked_amount, variation.asked_days = _amount(amount, "amount"), _days(days, "days")
    _save(actor, variation, "priced", amount=variation.asked_amount, days=variation.asked_days, sent_on=sent_on)
    return sent


@transaction.atomic
def change_price(actor, variation, sent_on, amount=None, days=None):
    """Correct the price, the days or the date of the one already sent."""
    sent = price(variation)
    if sent is None:
        raise ValidationError({"detail": "Record the price you sent first."})
    sent.sent_on = sent_on
    if sent.received_on and sent.received_on < sent_on:
        sent.received_on = None
    sent.save(update_fields=["sent_on", "received_on", "updated_at"])
    variation.asked_amount, variation.asked_days = _amount(amount, "amount"), _days(days, "days")
    return _save(actor, variation, "price_changed", amount=variation.asked_amount, days=variation.asked_days, sent_on=sent_on)


@transaction.atomic
def record_answer(actor, variation, answer, answered_on, amount=None, days=None, item=None, note="", number=""):
    """What the Engineer said. "Agreed" without figures means everything you asked for. Called again, it corrects it."""
    if answer in (PROPOSAL, REVISE):
        return _wants_a_proposal(actor, variation, answer, answered_on, item)
    if answer == ORDER:
        return record_order(actor, variation, answered_on, number, amount, days, item)
    if answer in (DISCUSSING, SOMETHING_ELSE):
        return _no_answer_yet(actor, variation, answer, answered_on, note, item)
    if answer not in Answer.values:
        raise ValidationError({"answer": "Say what they answered."})
    amount, days, asked = _amount(amount, "amount"), _days(days, "days"), price(variation)
    confirm.ask(actor, variation.event, [
        *guards.dates(variation.project, "they answered", answered_on, asked.sent_on if asked else variation.instructed_on, "your price went out" if asked else "you were told to make the change"),
        guards.more_than(variation.project, amount, variation.asked_amount, "you asked for"), guards.far_from(variation.project, amount, variation.asked_amount, "you asked for")])
    if answer == Answer.AGREED:
        amount = variation.asked_amount if amount is None else amount
        days = variation.asked_days if days is None else days
    elif answer != Answer.LESS:
        amount = days = None  # Nothing was agreed, so there are no figures.
    if not amount and in_an_ipa(variation):
        raise ValidationError({"amount": "Its money is already in an IPA. Take it out of that IPA first."})
    keep(actor, variation, item)
    before = variation.answer
    variation.answer, variation.answered_on, variation.agreed_amount, variation.agreed_days = answer, answered_on, amount, days
    variation.rest_accepted = variation.rest_accepted and answer == before
    _milestone(actor, variation, list(MILESTONE.values()), MILESTONE[answer], answered_on)
    # "Still being discussed" after this answer was taking it back, and it's now given again.
    variation.event.milestones.filter(kind="variation_discussing", on_date__gt=answered_on, undone_at__isnull=True).update(undone_at=timezone.now())
    sent = price(variation)
    if sent and sent.chase_on:
        sent.chase_on = None  # The reminder was for this answer.
        sent.save(update_fields=["chase_on", "updated_at"])
    _save(actor, variation, "answered", answer=answer, on=answered_on, amount=amount, days=days)
    return follow_notice(actor, variation)


def _wants_a_proposal(actor, variation, answer, on, item):
    """They accept it's a change and want a proposal, or want the one you sent changed. Nothing is ordered yet."""
    if variation.ordered_on:
        raise ValidationError({"answer": "The work is already ordered. Take the order off first."})
    if answer == REVISE and price(variation) is None:
        raise ValidationError({"answer": "Record the proposal you sent first."})
    if variation.answer:
        clear_answer(actor, variation)
    keep(actor, variation, item)
    if answer == PROPOSAL:
        variation.proposal_asked_on = on
        _milestone(actor, variation, ["proposal_asked"], "proposal_asked", on)
    else:
        variation.changes_asked_on = on
        # Each round stays on the trail.
        Milestone.objects.create(project=variation.project, event=variation.event, kind="proposal_changes", on_date=on, added_by=actor)
    return _save(actor, variation, "proposal_wanted", answer=answer, on=on)


def same_order(project, number, but=None):
    """Another variation that already has this order number, however it's written."""
    wanted = (find_references(number) or [str(number).strip().upper()])[0]
    others = Variation.objects.filter(project=project, event__binned_at__isnull=True).exclude(order_number="").exclude(pk=but.pk if but else None).select_related("event")
    return next((other for other in others if (find_references(other.order_number) or [other.order_number.upper()])[0] == wanted), None)


@transaction.atomic
def record_order(actor, variation, on, number="", amount=None, days=None, item=None):
    """The variation order. With a price it's also the answer: agreed, or agreed for less than you asked.

    Without one, the work is ordered and its price is still to be agreed. The same order can't be recorded on two changes.
    """
    number = str(number or "").strip()[:50]
    other = same_order(variation.project, number, variation) if number else None
    if other is not None:
        raise ValidationError({"number": f"{number} is already recorded on “{other.title}”."})
    amount, days = _amount(amount, "amount"), _days(days, "days")
    if amount is None and days is None and price(variation) is not None and not variation.answer:
        raise ValidationError({"amount": "Enter the price or the days the order gives. Enter 0 if it gives none."})
    keep(actor, variation, item)
    variation.ordered_on, variation.order_number, variation.in_writing, variation.changes_asked_on = on, number, True, None
    _milestone(actor, variation, ["variation_ordered"], "variation_ordered", on)
    _save(actor, variation, "ordered", number=number, on=on, amount=amount, days=days)
    if amount is None and days is None:
        return variation
    short = (variation.asked_amount is not None and (amount or 0) < variation.asked_amount) or (variation.asked_days is not None and (days or 0) < variation.asked_days)
    return record_answer(actor, variation, Answer.LESS if short else Answer.AGREED, on, amount if amount is not None else 0, days if days is not None else 0)


@transaction.atomic
def clear_order(actor, variation):
    """An order recorded by mistake. What was agreed stays, and the order is awaited again."""
    variation.ordered_on, variation.order_number = None, ""
    _milestone(actor, variation, ["variation_ordered"])
    return _save(actor, variation, "order_cleared")


def _no_answer_yet(actor, variation, answer, on, note, item):
    """Still talking, or something the choices don't cover. It goes on the trail, and no date changes."""
    from records.services import record_action

    note = str(note or "").strip()
    if answer == SOMETHING_ELSE and not note:
        raise ValidationError({"note": "Write what they said."})
    if answer == DISCUSSING and variation.answer:
        clear_answer(actor, variation)
    keep(actor, variation, item)
    if answer == DISCUSSING:
        Milestone.objects.create(project=variation.project, event=variation.event, kind="variation_discussing", on_date=on, added_by=actor)
    else:
        record_action(actor, variation.event, "What the Engineer said", note, on)
    return _save(actor, variation, "still_open", answer=answer, on=on)


def follow_notice(actor, variation):
    """Agreeing leaves nothing to claim, so the notice is settled with it. Taking the answer back opens it again."""
    over = variation.answer == Answer.AGREED or (variation.answer in NOT_AGREED and variation.rest_accepted)
    issue, done = notice(variation), variation.settled_notice
    if over and issue is not None and not issue.settled:
        issues.settle(actor, issue, Issue.Outcome.CLAIM_AGREED if issue.detailed_claim_id else Issue.Outcome.NO_CLAIM_NEEDED, variation.answered_on)
        variation.settled_notice = issue
        variation.save(update_fields=["settled_notice", "updated_at"])
    elif not over and done is not None:
        if done.settled:
            issues.reopen(actor, done)
        variation.settled_notice = None
        variation.save(update_fields=["settled_notice", "updated_at"])
    return variation


@transaction.atomic
def clear_answer(actor, variation):
    """An answer recorded by mistake, or replaced by a new price. It goes back to waiting."""
    if in_an_ipa(variation):
        raise ValidationError({"detail": "Its money is already in an IPA. Take it out of that IPA first."})
    variation.answer, variation.answered_on, variation.agreed_amount, variation.agreed_days, variation.rest_accepted = "", None, None, None, False
    _milestone(actor, variation, list(MILESTONE.values()))
    _save(actor, variation, "answer_cleared")
    return follow_notice(actor, variation)


@transaction.atomic
def accept_rest(actor, variation, accepted):
    """Take the Engineer's answer and claim no more, or take that back."""
    variation.rest_accepted = accepted
    _save(actor, variation, "rest_accepted", accepted=accepted)
    return follow_notice(actor, variation)


@transaction.atomic
def claim(actor, variation):
    """Claim what isn't agreed, on this event. It starts with the notice, unless that's already gone."""
    issue = issues.start(actor, variation.event, Issue.Kind.NOTICE)
    if not issue.wants_claim:
        issues.decide_claim(actor, issue, True)
    record_audit(actor, "variation.claimed", variation, issue=str(issue.pk))
    return issue


@transaction.atomic
def ask_for(actor, payment, variation, included, part=False):
    """Say the agreed money is in this month's IPA, or take that back. Only part of it leaves the rest for the next one."""
    if included and part:
        variation.part_asked_in.add(payment)
    else:
        variation.part_asked_in.remove(payment)
    if included and not part:
        variation.asked_for_in = payment
    elif variation.asked_for_in_id == payment.pk:
        variation.asked_for_in = None
    return _save(actor, variation, "asked_for", payment=payment.pk, included=included, part=part)


def in_an_ipa(variation):
    """Whether any of its money has been asked for, so its figures can't be cleared."""
    return variation.asked_for_in_id is not None or variation.part_asked_in.exists()


def parts(variation):
    """The IPAs that asked for only part of it, oldest first."""
    return sorted(variation.part_asked_in.all(), key=lambda payment: payment.month)


def to_ask_for(payment):
    """Agreed variations no IPA has asked for yet. They're offered on the next IPA due, and only there."""
    waiting = Payment.objects.filter(project=payment.project, closed_on__isnull=True).exclude(sent_records__kind=SentRecord.Kind.STATEMENT)
    if waiting.order_by("month").first() != payment:
        return []
    return list(Variation.objects.filter(project=payment.project, asked_for_in__isnull=True, agreed_amount__gt=0, event__status=Event.Status.OPEN,
                                         event__type=Event.Type.VARIATION, event__binned_at__isnull=True)
                .exclude(answer="").exclude(part_asked_in=payment).prefetch_related("part_asked_in").order_by("answered_on"))


def on_sent(actor, sent):
    """A price sent after an answer you didn't accept starts the wait again."""
    variation = of(sent.event)
    if variation is not None and sent.kind == SentRecord.Kind.PRICE and variation.changes_asked_on:
        variation.changes_asked_on = None  # This is the changed proposal.
        variation.save(update_fields=["changes_asked_on", "updated_at"])
    if variation is not None and sent.kind == SentRecord.Kind.PRICE and variation.answer in NOT_AGREED and not in_an_ipa(variation):
        clear_answer(actor, variation)


# Reading -----------------------------------------------------------------------------------------------------------

def for_filing(project):
    """Open variations, for choosing where an email belongs."""
    return Variation.objects.filter(project=project, event__type=Event.Type.VARIATION, event__binned_at__isnull=True, event__status=Event.Status.OPEN).select_related("event").order_by("-created_at")


def figures(variation, amount, days):
    """"AED 310,000 and 9 days", or whichever of the two is recorded. Empty when neither is."""
    parts = [f"{variation.project.currency} {amount:,.2f}".removesuffix(".00")] if amount is not None else []
    if days is not None:
        parts.append("no extra time" if days == 0 else "1 day" if days == 1 else f"{days} days")
    return " and ".join(parts)


def words(variation):
    """Everything recorded, in one plain paragraph, for the chatbot and the drafts."""
    sent = price(variation)
    said = [f"{variation.reference + ': ' if variation.reference else ''}{variation.title}: {status(variation)}.",
            {"noticed": f"The contractor thinks it's a change, and became aware of it on {variation.instructed_on or 'a day not recorded'}. Nobody instructed it.",
             "requested": f"They asked for a proposal on {variation.proposal_asked_on or 'a day not recorded'}."}.get(
                variation.began, f"Instructed on {variation.instructed_on or 'a day not recorded'}, {'in writing' if variation.in_writing else 'verbally only'}.")]
    if variation.proposal_asked_on and variation.began != Variation.Began.REQUESTED:
        said.append(f"They asked for a proposal on {variation.proposal_asked_on}.")
    if on_hold(variation):
        said.append("No variation order yet, so the work shouldn't start.")
    if sent:
        said.append(f"{'Proposal' if variation.proposal_asked_on else 'Price'} sent on {sent.sent_on}, asking for {figures(variation, variation.asked_amount, variation.asked_days) or 'an amount not recorded'}.")
    if variation.changes_asked_on:
        said.append(f"They asked for changes to it on {variation.changes_asked_on}.")
    if variation.ordered_on:
        said.append(f"Variation order {variation.order_number or '(no number recorded)'} arrived on {variation.ordered_on}.")
    if variation.answer:
        said.append(f"The Engineer answered on {variation.answered_on}, " + {
            Answer.NOT_VARIATION: "saying it isn't a variation and is part of the contract.", Answer.CANCELLED: "saying the change isn't going ahead.",
        }.get(variation.answer, f"agreeing {figures(variation, variation.agreed_amount, variation.agreed_days) or 'nothing'}."))
    elif discussed(variation):
        said.append(f"On {discussed(variation)} the Engineer said the price or time was still being discussed.")
    if claimed(variation):
        said.append("What isn't agreed is being claimed.")
    some = [f"{payment.month:%B %Y}" for payment in parts(variation)]
    if some:
        said.append(f"Part of its money was asked for in the {' and '.join(some)} IPA{'s' if len(some) > 1 else ''}.")
    if variation.asked_for_in_id:
        said.append(f"{'The rest of its' if some else 'Its'} money is in the {variation.asked_for_in.title}.")
    return " ".join(said)


def data(variation):
    """What the event's page shows beside the event itself."""
    sent = price(variation)
    return {
        "id": str(variation.pk), "reference": variation.reference, "instructed_on": variation.instructed_on, "in_writing": variation.in_writing, "began": variation.began,
        "proposal_asked_on": variation.proposal_asked_on, "order": {"number": variation.order_number, "on": variation.ordered_on} if variation.ordered_on else None,
        "stage": stage(variation), "status": status(variation),
        "asked": {"amount": variation.asked_amount, "days": variation.asked_days, "on": sent.sent_on if sent else None},
        "answer": variation.answer or None, "agreed": {"amount": variation.agreed_amount, "days": variation.agreed_days, "on": variation.answered_on},
        "discussed_on": discussed(variation), "rest_accepted": variation.rest_accepted, "claimed": claimed(variation),
        "payment": {"id": str(variation.asked_for_in_id), "month": f"{variation.asked_for_in.month:%B %Y}"} if variation.asked_for_in_id else None,
        "part_payments": [{"id": str(payment.pk), "month": f"{payment.month:%B %Y}"} for payment in parts(variation)],
    }
