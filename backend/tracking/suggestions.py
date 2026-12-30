"""Suggestion cards: fixed types, each with a reason, sources, a main action, limited edits, and dismiss reasons.

The AI or code proposes; a person decides. Accepting does exactly what the card says, with the values the person
chose. Nothing is sent. Edits use only dates, choices and record picks, so no typed text ever goes back to the AI.
"""
from dataclasses import dataclass
from datetime import date, timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from audit.services import record_audit
from core import confirm
from records.models import AISuggestion, Event, Item
from records.visibility import shared_items
from tracking import guards, issues, milestones, sending
from tracking.homes import home_of, record_link, reference
from tracking.models import Issue, SentRecord

T = AISuggestion.Type


@dataclass(frozen=True)
class Kind:
    title: str
    action: str
    small: bool = False  # Low risk: grouped as "small updates" with Accept all.
    edits: tuple = ()  # Fields a person can change: see EDITS.
    rule: str = ""  # The contract date rule it relies on, when one applies: a clause is then required.
    ai: bool = True  # The AI may propose it. The others are worked out by code.
    deadline: bool = False  # Tied to a contract deadline: "Remind me later" is never offered.
    done_records: str = ""  # What "Already done" records as sent, if anything.


KINDS = {
    T.NOTICE_NEEDED: Kind("Give notice", "Start the notice", edits=("aware_on",), rule="notice", done_records="notice"),
    T.LATE_ANSWER_NOTICE: Kind("A late answer may need a notice", "Start the notice", edits=("aware_on",), rule="notice", done_records="notice"),
    T.RFI_NEEDED: Kind("Ask the Engineer (RFI)", "Start the RFI", done_records="rfi"),
    T.RFI_ANSWERED: Kind("This answers your RFI", "Mark answered", small=True, edits=("answered_on",)),
    T.MARK_SENT: Kind("Mark as sent", "Yes, mark it as sent", edits=("sent_on",)),
    T.OUT_OF_DATE: Kind("Threadline is out of date", "Update"),
    T.SETTLED_CHECK: Kind("Is this settled?", "Settle it", edits=("outcome",)),
    T.REOPEN_EVENT: Kind("Reopen this event?", "Reopen"),
    T.TYPE_CHANGE: Kind("Is this %s?", "Yes, change it"),
    T.EFFECTS_ENDED: Kind("Have the effects ended?", "Record the end date", edits=("ended_on",)),
    # Payment cards open the form a person would fill in by hand, already filled in from the email.
    T.STATEMENT_SENT: Kind("Is this your %s IPA?", "Check and record it", ai=False),
    T.IPC_RECEIVED: Kind("Is this the IPC for %s?", "Check and record it", ai=False),
    T.PAYMENT_RECEIVED: Kind("Is this money for %s?", "Check and record it", ai=False),
    # The same for a variation: the price you sent, and the Engineer's answer to it.
    T.VARIATION_PRICED: Kind("Is this your price for this change?", "Check and record it"),
    T.VARIATION_ANSWERED: Kind("Is this their answer on this change?", "Check and record it"),
    T.IN_WRITING: Kind("Is this instruction in writing now?", "Yes, it is"),
    # The Engineer's reply to a claim. Saying yes only records it: what to do about it is asked next.
    T.CLAIM_REJECTED: Kind("Did the Engineer reject this claim?", "Yes, record it", edits=("rejected_on",)),
    T.DETAILS_ASKED: Kind("They asked for more on your claim", "Write a reply"),
    T.IN_DISPUTE: Kind("Is this claim now in dispute?", "Yes, mark it in dispute", edits=("disputed_on",)),
    T.AMENDMENT: Kind("Is this a signed amendment to your contract?", "Add it to the contract"),
}
CARD_TYPES = list(KINDS)
# The payment step each card is about, as tracking/reading.py names it, and the date its form asks for.
PAYMENT_STEPS = {T.STATEMENT_SENT: ("statement", "sent_on"), T.IPC_RECEIVED: ("ipc", "certified_on"), T.PAYMENT_RECEIVED: ("receipt", "received_on")}
# "Is this your notice?": what a sent email looks like, asked in its own words.
DOCUMENT_WORDS = {"notice": "notice", "claim": "claim", "interim_claim": "interim claim", "final_claim": "final claim", "rfi": "RFI",
                  "suspension": "notice of suspension", "termination": "notice of termination", "price": "price and time",
                  "confirmation": "confirmation of the instruction"}

# "Is this now a variation?": the type a card offers, read in its title.
NOW = {"variation": "now a variation", "access_delay": "an access delay", "information_delay": "an information delay",
       "site_conditions": "about site conditions", "other": "caused by something else"}

DISMISS_REASONS = {
    "already_done": "Already done",
    "doesnt_affect_us": "Doesn't affect us",
    "wrong_event": "Wrong event or payment",
    "not_required": "Not required by our contract",
    "other": "Other",
}
REMIND = {"tomorrow": 1, "three_days": 3, "next_week": 7}
OUTCOMES = {key: label for key, label in Issue.Outcome.choices if key not in ("answered", "fixed")}
EDITS = {
    "aware_on": ("When you became aware", "date"),
    "answered_on": ("Answered on", "date"),
    "sent_on": ("Date sent", "date"),
    "ended_on": ("When the effects ended", "date"),
    "rejected_on": ("Rejected on", "date"),
    "disputed_on": ("In dispute since", "date"),
    "outcome": ("How it ended", "choice"),
}


def _change_form(suggestion, item):
    """A variation card's form, filled in from the email: its date, the figures it gives and what it seems to say."""
    from tracking.reading import read_change

    from tracking.variations import price as price_sent

    found = read_change(item, answering=suggestion.type == T.VARIATION_ANSWERED)
    variation = suggestion.event.variation  # Agreeing starts from what was asked for.
    if "answer" in suggestion.ai_values:
        found["answer"] = suggestion.ai_values["answer"]  # The AI read the whole email. Empty when none clearly fits.
    from records.references import find_references

    orders = [ref for ref in find_references(f"{item.title}\n{found['quote']}") if ref.startswith(("VO-", "VOR-"))]
    return {"on": item.day.isoformat(), "lines": [], "number": orders[0] if len(orders) == 1 else "", "asked": {"amount": variation.asked_amount, "days": variation.asked_days, "on": sent.sent_on if (sent := price_sent(variation)) else None}, **found}


def values(suggestion):
    """The values in force: the person's choice where they made one, otherwise the proposal."""
    return {**suggestion.ai_values, **suggestion.chosen_values}


def visible_sources(suggestion, user):
    """Sources this person can see. Shared suggestions are built from shared records only."""
    ids = [s["item_id"] for s in suggestion.sources]
    seen = {str(item.pk): item for item in shared_items(suggestion.project).filter(pk__in=ids)}
    seen.update({str(item.pk): item for item in Item.objects.filter(pk__in=ids, owner=user)})
    return [(s, seen[s["item_id"]]) for s in suggestion.sources if s["item_id"] in seen]


def link_to(item, suggestion):
    """Where this person can open the record: on the event or payment it's filed under, otherwise their own inbox.

    A colleague's email is never in your inbox, so its link goes to the trail everyone shares.
    """
    here = {suggestion.event_id, suggestion.payment.file_id if suggestion.payment_id else None}
    links = list(item.event_links.filter(unlinked_at__isnull=True, event__binned_at__isnull=True).select_related("event").order_by("linked_at"))
    link = next((link for link in links if link.event_id in here), links[0] if links else None)
    if link is None:
        return f"/?item={item.pk}"
    return record_link(home_of(link.event), item.pk)


def due_date(suggestion):
    """The contract deadline a card is about, for ordering and for "never hidden"."""
    if suggestion.issue_id is None:
        return None
    if suggestion.type != T.NOTICE_NEEDED:
        return None  # Only cards about a deadline show one.
    first = suggestion.issue.deadlines.filter(status="open", contract_rule="notice").exclude(due_date=None).order_by("due_date").first()
    return first.due_date if first else None


def _cause(suggestion):
    from tracking.suggest_ai import CAUSES

    return CAUSES.get(suggestion.payload.get("cause"))


def prefill(suggestion, item):
    """What a payment card's form starts with: the date of the email, and the figures written in it.

    Read each time the card is shown, so an attachment read later still fills it in. quote is where the amount was
    found; an amount of None means the email doesn't say it clearly, and the form says so.
    """
    from tracking.reading import read

    step, date_key = PAYMENT_STEPS[suggestion.type]
    found = read(item, step)
    held = values(suggestion)
    return {"on": held.get(date_key) or item.day.isoformat(), "amount": held.get("amount") or found["amount"],
            "quote": found["quote"], "lines": found["lines"]}


def card(suggestion, user):
    kind = KINDS[suggestion.type]
    sources = visible_sources(suggestion, user)
    chosen = values(suggestion)
    edits = []
    for key in kind.edits:
        label, control = EDITS[key]
        entry = {"key": key, "label": label, "kind": control, "value": chosen.get(key), "ai_value": suggestion.ai_values.get(key)}
        if key == "outcome":
            entry["options"] = [{"id": k, "label": v} for k, v in OUTCOMES.items()]
        edits.append(entry)
    due = due_date(suggestion)
    document = suggestion.payload.get("kind", "notice") if suggestion.type == T.MARK_SENT else None
    title = f"Is this your {DOCUMENT_WORDS.get(document, 'document')}?" if document else kind.title
    if suggestion.type == T.RFI_ANSWERED and suggestion.issue and suggestion.issue.rfi:
        title = f"Has “{suggestion.issue.rfi.title}” been answered?"  # Names it, so it's clear wherever it's shown.
    if suggestion.type == T.TYPE_CHANGE:
        title = kind.title % NOW[suggestion.payload["to"]]
    form = None
    if suggestion.type in PAYMENT_STEPS:
        title = kind.title % f"{suggestion.payment.month:%B}"
        form = prefill(suggestion, sources[0][1]) if sources else {"on": None, "amount": None, "quote": "", "lines": []}
    if suggestion.type in VARIATION_ACTIONS and sources:
        form = _change_form(suggestion, sources[0][1])
    return {
        "id": str(suggestion.pk), "type": suggestion.type, "title": title, "action": kind.action, "document": document, "form": form, "small": kind.small,
        "reason": suggestion.reason, "new_evidence": suggestion.new_evidence,
        "event": reference(suggestion.event) if suggestion.event_id else None,
        "issue_id": str(suggestion.issue_id) if suggestion.issue_id else None,
        "payment": {"id": str(suggestion.payment_id), "month": f"{suggestion.payment.month:%B %Y}", "asked": suggestion.payment.asked_amount} if suggestion.payment_id else None,
        "sources": [{"item_id": str(item.pk), "title": item.title, "date": item.day, "quote": s.get("quote", ""), "link": link_to(item, suggestion)}
                    for s, item in sources],
        "clause": suggestion.clause or None, "cause": _cause(suggestion), "entitlement": suggestion.payload.get("entitlement"), "changes": suggestion.changes, "edits": edits,
        "checks": [q.text for q in questions(suggestion, sources[0][1] if sources else None)],
        "edited": bool(suggestion.chosen_values), "due_date": due, "can_remind": not kind.deadline,
        "remind_at": suggestion.remind_at, "dismiss_reasons": [{"id": k, "label": v} for k, v in DISMISS_REASONS.items()],
    }


# Cards that say the other side answered, so who it's from matters.
FROM_THEM = (T.VARIATION_ANSWERED, T.IN_WRITING, T.CLAIM_REJECTED, T.RFI_ANSWERED, T.IPC_RECEIVED, T.SETTLED_CHECK)
ORDERS = (T.VARIATION_ANSWERED, T.IN_WRITING)
LEAVES_IT = (Issue.Outcome.NO_CLAIM_NEEDED, Issue.Outcome.DROPPED)


def questions(suggestion, item):
    """What looks wrong about the email behind a card. Shown on it, and asked again when it's accepted."""
    if item is None:
        return []
    found = [guards.sender(item)] if suggestion.type in FROM_THEM else []
    return [q for q in found + ([guards.new_terms(item)] if suggestion.type in ORDERS else []) if q]


def _figures(suggestion, item, given):
    """The figures on a checked form that its email doesn't give."""
    if suggestion.type not in FORM_ACTIONS or not isinstance(given, dict):
        return None
    from tracking.payments import _amount

    lines = given.get("lines") if isinstance(given.get("lines"), list) else []
    amounts = [_amount(value) for value in [given.get("amount"), *(line.get("amount") for line in lines if isinstance(line, dict))] if value not in (None, "")]
    return guards.in_email(suggestion.project, item, amounts[0], amounts[1:]) if amounts else None


def showable(suggestion, user):
    """A card shows when it's pending, has a source the person can see, and isn't put off until later."""
    if suggestion.status != AISuggestion.Status.PENDING or suggestion.type not in KINDS:
        return False
    from tracking.suggest_checks import still_fits  # It builds on this module's neighbours.

    if suggestion.event_id and not still_fits(suggestion):
        return False  # Someone already recorded it.
    if suggestion.remind_at and suggestion.remind_at > timezone.localdate() and not KINDS[suggestion.type].deadline:
        return False
    sources = visible_sources(suggestion, user)
    if any(item.held_for and item.looked_at is None for _, item in sources):
        return False  # It's written to an AI, so nothing is suggested from it until someone has read it.
    return bool(sources) or not suggestion.sources


def pending(project, user, event=None):
    found = AISuggestion.objects.filter(project=project, type__in=CARD_TYPES, status=AISuggestion.Status.PENDING)
    if event is not None:
        found = found.filter(event=event)
    found = found.filter(event__binned_at__isnull=True).select_related("event", "issue", "payment").order_by("created_at")
    return [s for s in found if showable(s, user)]


# Proposing -------------------------------------------------------------------------------------------------------

@transaction.atomic
def propose(event, type, *, sources, reason="", clause=None, issue=None, ai_values=None, changes=None, actor=None, payload=None,
            payment=None, key=None):
    """Add a card, or add sources to the open card of the same type: the same thing in several emails is one card.

    A dismissed card only comes back when a source is new, and then it says what's new.
    """
    if type not in KINDS:
        raise ValueError(f"Not a suggestion type: {type}")
    ids = [s["item_id"] for s in sources]
    same = AISuggestion.objects.filter(event=event, type=type, issue=issue, payment=payment).order_by("-created_at")
    if key:
        # A card worked out by code is about one thing, such as one due date: the next interim claim is a new card.
        same = same.filter(payload__key=key)
        payload = {**(payload or {}), "key": key}
    open_card = same.filter(status=AISuggestion.Status.PENDING).first()
    if open_card is not None:
        known = {s["item_id"] for s in open_card.sources}
        added = [s for s in sources if s["item_id"] not in known]
        if added:
            open_card.sources += added
            open_card.evidence_ids = list({*open_card.evidence_ids, *[a["item_id"] for a in added]})
            open_card.save(update_fields=["sources", "evidence_ids"])
        if ai_values and not open_card.ai_values:
            open_card.ai_values = ai_values  # Code noticed the email first, and the AI has now read what it says.
            open_card.save(update_fields=["ai_values"])
        return open_card
    decided = same.exclude(status=AISuggestion.Status.PENDING).first()
    new_evidence = ""
    if decided is not None:
        seen = {str(pk) for pk in decided.evidence_ids}
        fresh = [i for i in ids if i not in seen]
        if not fresh:
            return None  # Nothing new since it was decided.
        titles = Item.objects.filter(pk__in=fresh).values_list("title", flat=True)
        new_evidence = ("New since you last decided: " + ", ".join(titles))[:300] if titles else ""
    suggestion = AISuggestion.objects.create(
        project=(event or payment).project, event=event, issue=issue, payment=payment, type=type, sources=sources, reason=reason[:500],
        clause=clause or {}, ai_values=ai_values or {}, changes=changes or [], evidence_ids=ids, new_evidence=new_evidence,
        item_id=ids[0] if ids else None, payload=payload or {},
    )
    record_audit(actor, "suggestion.proposed", suggestion, company=suggestion.project.company, type=type)
    return suggestion


# Deciding --------------------------------------------------------------------------------------------------------

def _clean_edit(kind, key, value):
    if key not in kind.edits:
        raise ValidationError({key: "This can't be changed here."})
    control = EDITS[key][1]
    if control == "date":
        try:
            return date.fromisoformat(str(value)).isoformat()
        except ValueError as error:
            raise ValidationError({key: "Choose a date."}) from error
    if value not in OUTCOMES:
        raise ValidationError({key: "Choose one of the options."})
    return value


@transaction.atomic
def edit(actor, suggestion, changes):
    """Save the person's choices exactly as made. The proposal stays beside them, for undo."""
    kind = KINDS[suggestion.type]
    for key, value in changes.items():
        suggestion.chosen_values[key] = _clean_edit(kind, key, value)
    suggestion.save(update_fields=["chosen_values"])
    record_audit(actor, "suggestion.edited", suggestion, chosen=suggestion.chosen_values, proposed=suggestion.ai_values)
    return suggestion


@transaction.atomic
def undo_edit(actor, suggestion):
    suggestion.chosen_values = {}
    suggestion.save(update_fields=["chosen_values"])
    record_audit(actor, "suggestion.edit_undone", suggestion)
    return suggestion


def _day(value, fallback):
    return date.fromisoformat(value) if value else fallback


def _first_source(suggestion):
    ids = [s["item_id"] for s in suggestion.sources]
    return Item.objects.filter(pk__in=ids).order_by("occurred_at").first()


@transaction.atomic
def accept(actor, suggestion, ticked=None, given=None):
    """Do what the card says. given is a payment card's checked form. Returns where the app should go next, if anywhere."""
    if suggestion.status != AISuggestion.Status.PENDING:
        raise ValidationError({"detail": "This suggestion was already decided."})
    chosen, event, issue = values(suggestion), suggestion.event, suggestion.issue
    first = _first_source(suggestion)
    today = timezone.localdate()
    outcome = chosen.get("outcome") if suggestion.type == T.SETTLED_CHECK else None
    confirm.ask(actor, suggestion, [*questions(suggestion, first), _figures(suggestion, first, given), guards.left_running(event, "settle") if outcome in LEAVES_IT else None])
    result = {"event_id": str(event.pk) if event else None}
    t = suggestion.type
    if t in (T.NOTICE_NEEDED, T.LATE_ANSWER_NOTICE):
        issue = issues.start(actor, event, Issue.Kind.NOTICE)
        issues.confirm_aware(actor, issue, _day(chosen.get("aware_on"), first.day if first else today))
    elif t == T.RFI_NEEDED:
        issue = issues.start(actor, event, Issue.Kind.QUESTION, new=True)
    elif t == T.RFI_ANSWERED:
        issues.answer(actor, issue, _day(chosen.get("answered_on"), first.day if first else today), first)
    elif t == T.MARK_SENT:
        kind = suggestion.payload.get("kind", SentRecord.Kind.NOTICE)
        from drafting.models import Publication

        publication = Publication.objects.filter(pk=suggestion.payload.get("publication_id"), project=suggestion.project).first()
        sending.mark_sent(actor, suggestion.project, kind=kind, title=publication.title if publication else first.title,
                          sent_on=_day(chosen.get("sent_on"), first.day), event=event, item=first,
                          publication=publication, recipient=", ".join((first.email.from_to_cc or {}).get("to") or []) if hasattr(first, "email") else "")
    elif t == T.OUT_OF_DATE:
        wanted = set(ticked if ticked is not None else [c["field"] for c in suggestion.changes])
        for change in suggestion.changes:
            if change["field"] in wanted:
                _apply_change(actor, suggestion, change)
    elif t == T.SETTLED_CHECK:
        issues.settle(actor, issue, chosen.get("outcome") or Issue.Outcome.CLAIM_AGREED)
    elif t == T.EFFECTS_ENDED:
        ended = _day(chosen.get("ended_on"), first.day if first else today)
        existing = milestones.current(event, "effects_ended")
        if existing:
            milestones.correct(actor, existing, ended)
        else:
            milestones.add(actor, event, "effects_ended", ended)
    elif t == T.CLAIM_REJECTED:
        from tracking import disputes

        disputes.reject(actor, issue, _day(chosen.get("rejected_on"), first.day if first else today))
    elif t == T.IN_WRITING:
        from tracking import variations

        variations.set_in_writing(actor, event.variation, True)
    elif t == T.IN_DISPUTE:
        from tracking import disputes

        disputes.start(actor, issue, _day(chosen.get("disputed_on"), first.day if first else today))
    elif t == T.AMENDMENT:
        result["link"] = _hold_amendment(actor, suggestion, first)
    elif t == T.DETAILS_ASKED and first is not None:
        result["link"] = f"/?item={first.pk}" if first.owner_id == actor.pk else link_to(first, suggestion)  # Your own email has "Draft response".
    elif t == T.TYPE_CHANGE:
        from records.services import update_event

        # A variation counts from the day of the instruction, not from when the event began.
        update_event(actor, event, change={"instructed_on": first.day} if first else None, type=suggestion.payload["to"])
    elif t in FORM_ACTIONS:
        FORM_ACTIONS[t](actor, suggestion, first, given)
    elif t == T.REOPEN_EVENT:
        event.status = Event.Status.OPEN
        event.save(update_fields=["status", "updated_at"])
    suggestion.status, suggestion.decided_by, suggestion.decided_at = AISuggestion.Status.ACCEPTED, actor, timezone.now()
    suggestion.issue = issue
    suggestion.save(update_fields=["status", "decided_by", "decided_at", "issue"])
    record_audit(actor, "suggestion.accepted", suggestion, type=t, values=given if t in FORM_ACTIONS else chosen)
    return result


def _hold_amendment(actor, suggestion, first):
    """Read the attached amendment and hold it on the Contract page, where a manager checks it's signed. Nothing changes yet."""
    from django.core.files.uploadedfile import SimpleUploadedFile

    from contracts.services import upload

    files = [a for a in first.attachments.all() if a.filename.lower().endswith((".pdf", ".docx"))] if first else []
    if len(files) != 1:
        return f"/contract?amendment={suggestion.event_id}"  # Nothing to read, or several to choose from: they pick the file.
    with files[0].file.open("rb") as held:
        upload(actor, suggestion.project, SimpleUploadedFile(files[0].filename, held.read()), amendment=True, event_id=suggestion.event_id)
    return "/contract"


def _checked(given, need=""):
    """The figures the person checked and saved. A card is never recorded from what was read alone."""
    from tracking.payments import _amount

    if not isinstance(given, dict):
        raise ValidationError({"detail": "Check the figures, then save them."})
    try:
        on = date.fromisoformat(str(given.get("on")))
    except ValueError as error:
        raise ValidationError({"on": "Choose a date."}) from error
    if need and given.get("amount") in (None, ""):
        raise ValidationError({"amount": need})
    return on, _amount(given["amount"]) if given.get("amount") not in (None, "") else None


def _statement_sent(actor, suggestion, first, given):
    from tracking import payments

    on, amount = _checked(given)
    payments.record_statement(actor, suggestion.payment, on, amount, item=first)


def _ipc(actor, suggestion, first, given):
    from tracking import payments

    on, amount = _checked(given, "Enter the amount certified. It's on the IPC.")
    lines = given.get("lines") or []
    if not isinstance(lines, list) or not all(isinstance(line, dict) for line in lines):
        raise ValidationError({"lines": "Send a list."})
    payments.record_ipc(actor, suggestion.payment, on, amount, lines, item=first)


def _receipt(actor, suggestion, first, given):
    from tracking import payments

    on, amount = _checked(given, "Enter the amount received.")
    payments.record_receipt(actor, suggestion.payment, on, amount, item=first)


PAYMENT_ACTIONS = {T.STATEMENT_SENT: _statement_sent, T.IPC_RECEIVED: _ipc, T.PAYMENT_RECEIVED: _receipt}


def _variation_priced(actor, suggestion, first, given):
    from tracking import variations

    on, amount = _checked(given)
    variations.record_price(actor, suggestion.event.variation, on, amount, given.get("days"), item=first)


def _variation_answered(actor, suggestion, first, given):
    from tracking import variations

    on, amount = _checked(given)
    variations.record_answer(actor, suggestion.event.variation, given.get("answer"), on, amount, given.get("days"), item=first, note=given.get("note"), number=given.get("number"))


VARIATION_ACTIONS = {T.VARIATION_PRICED: _variation_priced, T.VARIATION_ANSWERED: _variation_answered}
FORM_ACTIONS = {**PAYMENT_ACTIONS, **VARIATION_ACTIONS}  # Cards that record a form the person checked.


def _apply_change(actor, suggestion, change):
    """One ticked line of an out-of-date card."""
    when = date.fromisoformat(change["proposed"])
    if change["field"] == "aware_on" and suggestion.issue:
        issues.confirm_aware(actor, suggestion.issue, when)
    elif change["field"] == "aware_on":
        from records.services import update_event

        update_event(actor, suggestion.event, aware_on=when)  # No notice yet, so the event itself holds the day.
    elif change["field"] == "effects_ended_on" and suggestion.event:
        existing = milestones.current(suggestion.event, "effects_ended")
        if existing:
            milestones.correct(actor, existing, when)
        else:
            milestones.add(actor, suggestion.event, "effects_ended", when)


@transaction.atomic
def dismiss(actor, suggestion, reason, done_on=None):
    if reason not in DISMISS_REASONS:
        raise ValidationError({"reason": "Choose a reason."})
    kind = KINDS[suggestion.type]
    if reason == "already_done":
        if done_on is None:
            raise ValidationError({"done_on": "When was it done?"})
        if kind.done_records and suggestion.event:
            # Recorded as sent on that date, so its due date completes and the trail shows it.
            sending.mark_sent(actor, suggestion.project, kind=kind.done_records, title=f"{kind.title} (recorded as already done)",
                              sent_on=done_on, event=suggestion.event)
    suggestion.status, suggestion.decided_by, suggestion.decided_at = AISuggestion.Status.REJECTED, actor, timezone.now()
    suggestion.dismiss_reason, suggestion.done_on = reason, done_on
    turned_down = {T.NOTICE_NEEDED: "notice_not_needed", T.RFI_NEEDED: "first_step_not_needed"}.get(suggestion.type)
    if turned_down and suggestion.event and reason != "already_done":
        if turned_down == "notice_not_needed":
            confirm.ask(actor, suggestion.event, [guards.left_running(suggestion.event, "no-notice")])
        # The plain step says the same thing, so it goes too. "Ask me again" on the event brings it back.
        setattr(suggestion.event, turned_down, True)
        suggestion.event.save(update_fields=[turned_down, "updated_at"])
    suggestion.save(update_fields=["status", "decided_by", "decided_at", "dismiss_reason", "done_on"])
    record_audit(actor, "suggestion.dismissed", suggestion, reason=reason, done_on=str(done_on) if done_on else None)
    return suggestion


@transaction.atomic
def remind_later(actor, suggestion, choice):
    if KINDS[suggestion.type].deadline:
        raise ValidationError({"detail": "A contract deadline can't be put off."})
    if choice not in REMIND:
        raise ValidationError({"choice": "Choose when to be reminded."})
    suggestion.remind_at = timezone.localdate() + timedelta(days=REMIND[choice])
    suggestion.save(update_fields=["remind_at"])
    record_audit(actor, "suggestion.remind_later", suggestion, until=str(suggestion.remind_at))
    return suggestion
