"""Variations: a change to the work, from being told to make it to asking for the money in a monthly statement.

Each step is something a person records or accepts, and any of them can be corrected. Due dates come only from the
contract's own confirmed periods. Nothing here calls the AI.
"""
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from audit.services import record_audit
from records.models import Event, ItemEventLink
from tracking import contract_dates, issues, payments
from tracking.models import Issue, Milestone, Payment, SentRecord, Variation

Answer = Variation.Answer
CHANGEABLE = ("title", "reference", "description", "instructed_on")
# What each rule usually counts from, for a contract date saved without saying.
USUAL_START = {"verbal_confirmation": "instructed", "variation_price": "instructed", "variation_reply": "price_sent", "notice": "aware"}
MAX_DAYS = 3650


def price(variation):
    """The latest price and time sent for it, or None. An earlier one stays on the trail."""
    return variation.file.sent_records.filter(kind=SentRecord.Kind.PRICE).order_by("-sent_on", "-created_at").first()


def confirmation(variation):
    """Your letter confirming what you were told to do, when there was no written instruction."""
    return variation.file.sent_records.filter(kind=SentRecord.Kind.CONFIRMATION).order_by("-sent_on").first()


def claim_event(variation):
    """The event linked to it, unless it's in the Bin."""
    return variation.event if variation.event_id and variation.event.binned_at is None else None


def claimed(variation):
    """The linked event once it follows a notice. One that only holds an RFI protects nothing yet."""
    event = claim_event(variation)
    return event if event is not None and event.issues.filter(kind=Issue.Kind.NOTICE).exists() else None


def starts(variation):
    """The dates a period can count from. Being told to make a change is when you became aware of what it costs you."""
    sent = price(variation)
    return {"instructed": variation.instructed_on, "aware": variation.instructed_on, "price_sent": sent.sent_on if sent else None}


def explain(variation, rule):
    """How a due date on it is worked out, or None while it has none."""
    return contract_dates.count(variation.project, rule, starts(variation), USUAL_START[rule])


def stage(variation):
    """What it's waiting for. Steps can happen in any order, so each is judged on what's recorded, not the one before."""
    if variation.closed_on:
        return "closed"
    if variation.answer == Answer.LESS and not variation.rest_accepted and claimed(variation) is None:
        return "decide"
    if variation.answer:
        return "statement" if owed(variation) and variation.asked_for_in_id is None else "finish"
    if price(variation) is not None:
        return "answer"
    return "price" if variation.in_writing else "verbal"


def owed(variation):
    """Money the Engineer agreed, which is only paid once a monthly statement asks for it."""
    return variation.agreed_amount if variation.answer and variation.agreed_amount else payments.ZERO


def status(variation):
    """One plain phrase for the list. Worked out, never typed."""
    current = stage(variation)
    if current == "closed":
        return "Closed"
    if current == "decide":
        return "Not agreed"
    if variation.answer == Answer.LESS and claimed(variation):
        return "Not agreed, claimed in an event"
    return {
        "verbal": "Not in writing yet", "price": "Price not sent", "answer": "With the Engineer, to agree the price and time",
        "statement": "Agreed, to be paid with a month's work", "finish": "Agreed",
    }[current]


def unanswered_notice(variation):
    """Whether a notice may still be needed: nothing's agreed, and nobody said it costs no time or needs none."""
    return not (variation.answer or variation.closed_on or variation.notice_not_needed or variation.asked_days == 0 or claimed(variation))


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
    Milestone.objects.filter(event=variation.file, kind__in=kinds, undone_at__isnull=True).update(undone_at=timezone.now())
    if kind and on:
        Milestone.objects.create(project=variation.project, event=variation.file, kind=kind, on_date=on, added_by=actor)


def _save(actor, variation, action, **details):
    variation.save()
    record_audit(actor, f"variation.{action}", variation, **{key: str(value) for key, value in details.items()})
    return variation


@transaction.atomic
def add(actor, project, title, reference="", description="", instructed_on=None, in_writing=True):
    """A new variation. One that was only said out loud is dated on the trail, as no email shows it."""
    title = str(title or "").strip()
    if not title:
        raise ValidationError({"title": "Give the change a short name."})
    variation = Variation.objects.create(project=project, title=title[:300], reference=str(reference or "").strip()[:50],
                                         description=str(description or "").strip(), instructed_on=instructed_on, in_writing=in_writing)
    if not in_writing:
        _milestone(actor, variation, ["instructed"], "instructed", instructed_on)
    record_audit(actor, "variation.created", variation, company=project.company, in_writing=in_writing)
    return variation


@transaction.atomic
def change(actor, variation, **fields):
    """Correct what it's called or when you were told. Due dates counted from that day follow."""
    before = {key: str(getattr(variation, key)) for key in fields}
    for key, value in fields.items():
        if key not in CHANGEABLE:
            raise ValidationError({key: "This can't be changed here."})
        setattr(variation, key, value)
    if not variation.title.strip():
        raise ValidationError({"title": "Give the change a short name."})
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
    if variation.file not in here:
        services.file_item(actor, item, [*here, variation.file])


@transaction.atomic
def record_price(actor, variation, sent_on, amount=None, days=None, item=None, publication=None):
    """Your price and time went out. After an answer you didn't accept, this is a new price and the answer is awaited again."""
    from tracking.sending import mark_sent

    keep(actor, variation, item)
    title = publication.title if publication else item.title if item else f"Price and time: {variation.title}"
    sent = mark_sent(actor, variation.project, kind=SentRecord.Kind.PRICE, title=title, sent_on=sent_on, event=variation.file,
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
def record_answer(actor, variation, answer, answered_on, amount=None, days=None, item=None):
    """What the Engineer agreed. "Agreed" without figures means everything you asked for. Called again, it corrects it."""
    if answer not in Answer.values:
        raise ValidationError({"answer": "Say whether they agreed."})
    amount, days = _amount(amount, "amount"), _days(days, "days")
    if answer == Answer.AGREED:
        amount = variation.asked_amount if amount is None else amount
        days = variation.asked_days if days is None else days
    if variation.asked_for_in_id and not amount:
        raise ValidationError({"amount": "Its money is already in a statement. Take it out of that statement first."})
    keep(actor, variation, item)
    variation.answer, variation.answered_on, variation.agreed_amount, variation.agreed_days = answer, answered_on, amount, days
    variation.rest_accepted = variation.rest_accepted and answer == Answer.LESS
    kind = "variation_agreed" if answer == Answer.AGREED else "variation_less"
    _milestone(actor, variation, ["variation_agreed", "variation_less"], kind, answered_on)
    sent = price(variation)
    if sent and sent.chase_on:
        sent.chase_on = None  # The reminder was for this answer.
        sent.save(update_fields=["chase_on", "updated_at"])
    return _save(actor, variation, "answered", answer=answer, on=answered_on, amount=amount, days=days)


@transaction.atomic
def clear_answer(actor, variation):
    """An answer recorded by mistake, or replaced by a new price. It goes back to waiting."""
    if variation.asked_for_in_id:
        raise ValidationError({"detail": "Its money is already in a statement. Take it out of that statement first."})
    variation.answer, variation.answered_on, variation.agreed_amount, variation.agreed_days, variation.rest_accepted = "", None, None, None, False
    _milestone(actor, variation, ["variation_agreed", "variation_less"])
    return _save(actor, variation, "answer_cleared")


@transaction.atomic
def accept_rest(actor, variation, accepted):
    """Take the Engineer's figures and claim no more, or take that back."""
    variation.rest_accepted = accepted
    return _save(actor, variation, "rest_accepted", accepted=accepted)


@transaction.atomic
def need_notice(actor, variation, needed):
    variation.notice_not_needed = not needed
    return _save(actor, variation, "notice_needed", needed=needed)


@transaction.atomic
def claim(actor, variation):
    """The event that protects or claims the rest, made on first use, with its notice as the next step."""
    aware_on = variation.answered_on if variation.answer else variation.instructed_on
    if claim_event(variation) is not None:
        issues.start(actor, variation.event, Issue.Kind.NOTICE, aware_on=aware_on)  # Already there, or added to it.
    else:
        from tracking.linked_claims import open_claim

        variation.event = open_claim(actor, variation.project, variation.file, title=f"{variation.title}: claim", description=variation.description, aware_on=aware_on)
        _save(actor, variation, "claimed", event=variation.event_id)
    return variation.event


@transaction.atomic
def ask_for(actor, payment, variation, included):
    """Say the agreed money is in this month's statement, or take that back."""
    variation.asked_for_in = payment if included else None
    return _save(actor, variation, "asked_for", payment=payment.pk, included=included)


def to_ask_for(payment):
    """Agreed variations no statement has asked for yet. They're offered on the next statement due, and only there."""
    waiting = Payment.objects.filter(project=payment.project, closed_on__isnull=True).exclude(sent_records__kind=SentRecord.Kind.STATEMENT)
    if waiting.order_by("month").first() != payment:
        return []
    return list(Variation.objects.filter(project=payment.project, asked_for_in__isnull=True, closed_on__isnull=True, agreed_amount__gt=0,
                                         file__binned_at__isnull=True).exclude(answer="").order_by("answered_on"))


@transaction.atomic
def set_closed(actor, variation, closed):
    """Nothing more to do, or there is after all. Everything recorded stays either way."""
    variation.closed_by, variation.closed_on = (actor, timezone.localdate()) if closed else (None, None)
    variation.file.status = Event.Status.CLOSED if closed else Event.Status.OPEN
    variation.file.save(update_fields=["status", "updated_at"])
    return _save(actor, variation, "closed" if closed else "reopened")


def on_sent(actor, sent):
    """A price sent after an answer you didn't accept starts the wait again."""
    variation = sent.event.variation
    if sent.kind == SentRecord.Kind.PRICE and variation.answer == Answer.LESS and variation.asked_for_in_id is None:
        clear_answer(actor, variation)


# Reading -----------------------------------------------------------------------------------------------------------

def for_filing(project):
    """Open variations, for choosing where an email belongs."""
    return Variation.objects.filter(project=project, file__binned_at__isnull=True, closed_on__isnull=True).select_related("file").order_by("-created_at")


def figures(variation, amount, days):
    """"AED 310,000 and 9 days", or whichever of the two is recorded. Empty when neither is."""
    parts = [f"{variation.project.currency} {amount:,.2f}".removesuffix(".00")] if amount is not None else []
    if days is not None:
        parts.append("no extra time" if days == 0 else "1 day" if days == 1 else f"{days} days")
    return " and ".join(parts)


def words(variation):
    """Everything recorded, in one plain paragraph, for the chatbot and the drafts."""
    sent, event = price(variation), claimed(variation)
    said = [f"{variation.reference + ': ' if variation.reference else ''}{variation.title}: {status(variation)}.",
            f"Instructed on {variation.instructed_on or 'a day not recorded'}, {'in writing' if variation.in_writing else 'verbally only'}."]
    if sent:
        said.append(f"Price sent on {sent.sent_on}, asking for {figures(variation, variation.asked_amount, variation.asked_days) or 'an amount not recorded'}.")
    if variation.answer:
        said.append(f"The Engineer answered on {variation.answered_on}, agreeing {figures(variation, variation.agreed_amount, variation.agreed_days) or 'nothing'}.")
    if event:
        said.append(f"What isn't agreed is followed in the event “{event.title}”.")
    if variation.asked_for_in_id:
        said.append(f"Its money is in the {variation.asked_for_in.title}.")
    return " ".join(said)


def data(variation, full=False):
    sent, event = price(variation), claim_event(variation)
    result = {
        "id": str(variation.pk), "title": variation.title, "reference": variation.reference, "description": variation.description, "file_id": str(variation.file_id),
        "instructed_on": variation.instructed_on, "in_writing": variation.in_writing, "stage": stage(variation), "status": status(variation),
        "asked": {"amount": variation.asked_amount, "days": variation.asked_days, "on": sent.sent_on if sent else None},
        "answer": variation.answer or None, "agreed": {"amount": variation.agreed_amount, "days": variation.agreed_days, "on": variation.answered_on},
        "event": {"id": str(event.pk), "title": event.title} if event else None, "closed_on": variation.closed_on,
        "payment": {"id": str(variation.asked_for_in_id), "month": f"{variation.asked_for_in.month:%B %Y}"} if variation.asked_for_in_id else None,
    }
    if full:
        result.update(rest_accepted=variation.rest_accepted, notice_not_needed=variation.notice_not_needed, binned=variation.file.binned_at is not None,
                      records=ItemEventLink.objects.filter(event=variation.file, unlinked_at__isnull=True).count())
    return result
