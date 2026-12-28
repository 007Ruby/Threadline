"""Why a date is what it is: the clause, what started the clock and the count, each with a link to check it.

Every "Why?" in the app is built here, so the same date is explained the same way everywhere. What a word means is the
question mark's job, and never mentions this contract.
"""
from records.models import ItemEventLink
from records.selectors import deadline_source
from records.visibility import link_shared
from tracking import payments, variations
from tracking.homes import home_of, record_link
from tracking.models import ContractDate
from tracking.rules import BY_KEY, STARTS


def _why(place, **found):
    """One shape for every answer. place is the event or payment the date is on, so there's always somewhere to check."""
    return {"clause": None, "record": None, "started": "", "start": None, "start_label": "", "days": None, "basis": "calendar", "due": None,
            "origin": "contract", "entered_by": None, "target_by": None, "changed": None, "accepted_by": None, "reason": "",
            "place": place, **found}


def _event_place(event):
    home = home_of(event)
    return {"title": home["title"], "link": home["link"]}


def _payment_place(payment):
    return _event_place(payment.file)


def _record(item, day, place):
    return {"item_id": str(item.pk), "title": item.title, "date": day, "link": record_link(place, item.pk)}


def _from_sent(sent, event, place):
    """The document that started the clock: its email or letter here, or the version published in Threadline."""
    if sent is None:
        return None
    if sent.item_id and ItemEventLink.objects.filter(event=event, item=sent.item, unlinked_at__isnull=True).filter(link_shared()).exists():
        return _record(sent.item, sent.sent_on, place)
    if sent.publication_id:
        return {"item_id": "", "title": sent.title, "date": sent.sent_on, "link": f"/published/{sent.publication_id}"}
    return None


def _sent_behind(issue, starts_from):
    """The document an issue's date counts from, when it counts from one."""
    if issue is None:
        return None
    return {
        "rfi_sent": issue.rfi, "previous_claim": issue.last_interim or issue.detailed_claim,
        "claim_received": issue.final_claim or issue.detailed_claim, "notice_sent": issue.warning,
    }.get(starts_from)


def _issue_record(event, issue, starts_from, start, place):
    sent = _sent_behind(issue, starts_from)
    if sent is not None:
        return _from_sent(sent, event, place), f"“{sent.title}” was marked as sent"
    link = (
        ItemEventLink.objects.filter(event=event, unlinked_at__isnull=True, item__occurred_at__date=start)
        .filter(link_shared()).select_related("item").order_by("item__occurred_at").first()
    )
    return (_record(link.item, start, place) if link else None), "The date was set by hand"


def of_deadline(deadline, user):
    """Behind a due date on an event or payment."""
    event = deadline.event
    place = _event_place(event)
    changed = {"to": deadline.due_date, "reason": deadline.override_reason} if deadline.due_date_override else None
    count = {"start": deadline.start_date, "days": deadline.period_days, "basis": deadline.day_basis, "due": deadline.calculated_due_date, "changed": changed}
    if not deadline.contract_rule:
        source = deadline_source(deadline, user)
        record = source["start_record"]
        if record:
            record = {"item_id": record["item_id"], "title": record["title"], "date": record["date"], "link": f"/events/{record['event_id']}?item={record['item_id']}"}
            if event.is_payment:
                record["link"] = record_link(place, record["item_id"])
        return _why(place, clause=source["clause"], record=record, started="The date was set by hand", origin=source["origin"],
                    entered_by=source["confirmed_by"] if source["origin"] == "manual" else None,
                    accepted_by=source["confirmed_by"] if source["origin"] == "ai" else None, reason=source["reason"], **count)
    rule = ContractDate.objects.filter(project=event.project, rule=deadline.contract_rule).select_related("confirmed_by").first()
    record, started = _issue_record(event, deadline.issue, deadline.starts_from, deadline.start_date, place)
    return _why(place, clause=rule.clause if rule else None, record=record, started=started, start_label=STARTS.get(deadline.starts_from, ""),
                entered_by=rule.entered_by if rule else None, **count)


STARTED = {"month_end": "The month's work ended", "statement": "The statement was marked as sent", "ipc": "The IPC was recorded", "invoice": "The tax invoice was marked as sent"}


def _payment_start(payment, counted_from):
    """What started a payment's clock, and in words for when there's no email to open."""
    key = counted_from.split("_")[0]
    sent = {"statement": payments.statement, "invoice": payments.invoice}.get(key)
    return (_from_sent(sent(payment), payment.file, _payment_place(payment)) if sent else None), STARTED.get(key, STARTED["month_end"])


def of_payment(payment, rule):
    """Behind one of a payment's due dates. None when it has no date."""
    found = payments.explain(payment, rule)
    if found is None:
        return None
    record, started = _payment_start(payment, found["counted_from"])
    return _why(_payment_place(payment), clause=found["clause"], record=record, started=started, start=found["start"], start_label=found["counted_from_label"],
                days=found["days"], basis=found["basis"], due=found["due"], entered_by=found["entered_by"])


VARIATION_STARTED = {"instructed": "You were told to make the change", "aware": "You were told to make the change", "price_sent": "Your price was marked as sent"}


def _variation_start(variation, counted_from):
    """What started a variation's clock: the price you sent, or the first shared record from the day you were told."""
    place = _event_place(variation.event)
    if counted_from == "price_sent":
        record = _from_sent(variations.price(variation), variation.event, place)
    else:
        link = (
            ItemEventLink.objects.filter(event=variation.event, unlinked_at__isnull=True, item__occurred_at__date=variation.instructed_on)
            .filter(link_shared()).select_related("item").order_by("item__occurred_at").first()
        )
        record = _record(link.item, variation.instructed_on, place) if link else None
    return record, VARIATION_STARTED.get(counted_from, "The date was recorded here")


def of_variation(variation, rule):
    """Behind one of a variation's due dates. None when it has no date."""
    found = variations.explain(variation, rule)
    if found is None:
        return None
    record, started = _variation_start(variation, found["counted_from"])
    return _why(_event_place(variation.event), clause=found["clause"], record=record, started=started, start=found["start"], start_label=found["counted_from_label"],
                days=found["days"], basis=found["basis"], due=found["due"], entered_by=found["entered_by"])


def of_notice(event):
    """Behind a notice nobody has started yet, counted from the day you became aware."""
    from tracking import event_next  # It explains its dates here.

    found = event_next.explain(event)
    if found is None:
        return None
    variation = variations.of(event)
    place, start = _event_place(event), found["start"]
    link = (
        ItemEventLink.objects.filter(event=event, unlinked_at__isnull=True, item__occurred_at__date=start)
        .filter(link_shared()).select_related("item").order_by("item__occurred_at").first()
    )
    return _why(place, clause=found["clause"], record=_record(link.item, start, place) if link else None,
                started="You were told to make the change" if variation and not event.aware_on else "You became aware of it", start=start, start_label=found["counted_from_label"],
                days=found["days"], basis=found["basis"], due=found["due"], entered_by=found["entered_by"])


def of_target(project, rule, start, target, *, issue=None, payment=None, variation=None):
    """Behind a person's own target: who set it, and what the contract does say, if anything."""
    date = ContractDate.objects.get(project=project, rule=rule)
    label = date.counted_from or BY_KEY[rule].start
    if payment:
        place, (record, started) = _payment_place(payment), _payment_start(payment, label)
    elif variation:
        place, (record, started) = _event_place(variation.event), _variation_start(variation, label)
    else:
        place = _event_place(issue.event)
        record, started = _issue_record(issue.event, issue, label, start, place)
    return _why(place, clause=date.clause, record=record, started=started, start=start, start_label=STARTS.get(label, ""),
                days=target["days"], basis=target["basis"], due=target["on"], origin="target", target_by=target["by"])
