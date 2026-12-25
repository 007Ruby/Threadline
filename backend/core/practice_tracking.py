"""Practice data for contract dates, issues, the trail, payments and one suggestion card of every kind.

Added by seed_practice after the practice emails. Cards the AI would make are made here directly, quoting the practice
records and contract word for word, so every card can be tried without an OpenAI key. The practice seed guide
describes each one.
"""
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from contracts.search import current_chunks
from core.demo_data import DETAILED_42, NOTICE_28, PAYMENT_56
from records import services
from records.models import AISuggestion, Deadline, Event, Item
from tracking import issues, milestones, payments, suggestions
from tracking.checks import run_checks
from tracking.models import ContractDate, Issue, Payment, PaymentLine, SentRecord

T = AISuggestion.Type

# Events added for practice cards, beyond the practice emails' own events.
EXTRA_EVENTS = [
    "Hoarding damage on Al Reem Street (practice cards)", "Site access road closure (practice, closed)", "Level 3 slab pour delay (practice)",
]

# (rule, state, days, counted from, quote in the contract or "", confirmed). Unconfirmed rows show "Check this".
CONTRACT_DATES = [
    ("notice", "period", 28, "aware", NOTICE_28, True),
    ("detailed_claim", "period", 42, "aware", DETAILED_42, True),
    ("interim_claims", "period", 30, "previous_claim", "", True),
    ("final_claim", "period", 28, "effects_ended", "", True),
    ("engineer_reply", "period", 42, "claim_received", "", True),
    ("rfi_reply", "no_fixed_period", None, "rfi_sent", "", True),
    ("monthly_statement", "period", 7, "month_end", "", True),
    ("ipc", "period", 28, "statement_sent", "", True),
    ("tax_invoice", "not_found", None, "ipc_certified", "", True),
    ("payment", "period", 56, "ipc_received", PAYMENT_56, True),
    ("suspension_notice", "period", 21, "notice_sent", "", True),
    ("termination_notice", "period", 14, "notice_sent", "", False),
]


def _chunk(project, quote):
    return current_chunks(project).filter(text__icontains=quote[:40]).first() if quote else None


def _clause(project, quote):
    chunk = _chunk(project, quote)
    if chunk is None:
        return {}
    label = f"{chunk.part.name if chunk.part else ''}, {chunk.heading}".strip(", ")
    return {"chunk_id": str(chunk.pk), "label": label[:300], "quote": quote}


def contract_dates(user, project):
    for rule, state, days, start, quote, confirmed in CONTRACT_DATES:
        chunk = _chunk(project, quote)
        values = {"state": state, "period_days": days, "day_basis": "calendar", "counted_from": start}
        date = ContractDate(project=project, rule=rule, source_chunk=chunk, source_quote=quote,
                            source_label=_clause(project, quote).get("label", ""))
        if confirmed:
            for key, value in values.items():
                setattr(date, key, value)
            date.confirmed_by, date.confirmed_at = user, timezone.now()
        else:
            date.suggested = {**values, "reason": "Read from the contract.", "quote": quote,
                              "chunk_id": str(chunk.pk) if chunk else None, "label": date.source_label}
        date.save()


def _item(project, title):
    return Item.objects.filter(project=project, title=title).first()


def _source(item, words=12):
    """The first words of the record, quoted exactly."""
    return [{"item_id": str(item.pk), "quote": " ".join(item.body.split()[:words])}]


def _sent(user, item, kind, event=None, payment=None, title=None):
    return SentRecord.objects.create(project=item.project, event=event, payment=payment, kind=kind, item=item, marked_by=user,
                                     title=title or item.title, sent_on=item.occurred_at.date(), method=SentRecord.Method.EMAIL)


def seed(user, project, events, noor):
    today = timezone.localdate()
    contract_dates(user, project)
    crane, groundwater, ei044, ipc7 = (events[key] for key in ("crane", "groundwater", "ei044", "ipc7"))

    # Groundwater: the notice went out, so "Do you want to claim?" comes next, and the awareness date is out of date.
    site, notice = _item(project, "Building D excavation — groundwater at -4.2 m"), _item(project, "Notice under Sub-Clauses 4.12 and 20.1 — groundwater at Building D")
    gw = Issue.objects.create(project=project, event=groundwater, kind=Issue.Kind.NOTICE, started_by=user,
                              aware_on=notice.occurred_at.date(), aware_confirmed=True)
    issues.ensure_due_dates(gw, user)
    gw.notice = _sent(user, notice, SentRecord.Kind.NOTICE, event=groundwater)
    gw.save()
    gw.deadlines.filter(contract_rule="notice").update(status=Deadline.Status.DONE, status_reason="Sent.")
    suggestions.propose(groundwater, T.OUT_OF_DATE, sources=[{"item_id": str(site.pk), "quote": "hit water at -4.2 m this morning"}], issue=gw,
                        reason="The site team found the water two days before the date Threadline holds.",
                        changes=[{"field": "aware_on", "label": "Became aware", "current": gw.aware_on.isoformat(), "proposed": site.occurred_at.date().isoformat()}])

    # Crane: the breakdown calls for a notice under the contract's notice clause.
    breakdown = _item(project, "TC-1 out of service — slewing gearbox")
    suggestions.propose(crane, T.NOTICE_NEEDED, sources=[{"item_id": str(breakdown.pk), "quote": "TC-1's slewing gearbox failed during the morning lift"}],
                        clause=_clause(project, NOTICE_28), ai_values={"aware_on": breakdown.occurred_at.date().isoformat()},
                        reason="The breakdown delays lifting for Building D, which may give more time or money.")

    # EI-044: the instruction leaves the membrane detail unclear, so an RFI is suggested.
    instruction = _item(project, "Engineer's Instruction EI-044 — podium waterproofing")
    suggestions.propose(ei044, T.RFI_NEEDED, sources=[{"item_id": str(instruction.pk), "quote": "replace the specified bituminous membrane on the podium deck"}],
                        reason="The instruction doesn't say how the new membrane meets the existing upstands.")

    # A practice event holding the cards that need an issue at a later step.
    practice = services.create_event(user, project, title=EXTRA_EVENTS[0],
                                     description="A practice event with one card for each later step.")

    def record(title, body, days_ago, sent=False):
        item = services.create_manual_item(user, project, title, body, today - timedelta(days=days_ago))
        services.file_item(user, item, [practice])
        return item

    late_answer = record("RFI-31 answer — hoarding line", "The hoarding line is confirmed as shown on drawing HG-02, answered 26 days after the RFI.", 3)
    rfi = Issue.objects.create(project=project, event=practice, kind=Issue.Kind.QUESTION, started_by=user)
    rfi.rfi = SentRecord.objects.create(project=project, event=practice, kind=SentRecord.Kind.RFI, title="RFI-31 hoarding line", sent_on=today - timedelta(days=29), marked_by=user)
    rfi.save()
    suggestions.propose(practice, T.RFI_ANSWERED, sources=_source(late_answer), issue=rfi, ai_values={"answered_on": late_answer.occurred_at.date().isoformat()},
                        reason="This email answers RFI-31.")
    suggestions.propose(practice, T.LATE_ANSWER_NOTICE, sources=_source(late_answer), clause=_clause(project, NOTICE_28),
                        ai_values={"aware_on": late_answer.occurred_at.date().isoformat()}, reason="The answer came late, which may itself delay the works.")

    claim = Issue.objects.create(project=project, event=practice, kind=Issue.Kind.NOTICE, started_by=user, wants_claim=True,
                                 aware_on=today - timedelta(days=90), aware_confirmed=True)
    claim.notice = SentRecord.objects.create(project=project, event=practice, kind=SentRecord.Kind.NOTICE, title="Notice: hoarding damage", sent_on=today - timedelta(days=80), marked_by=user)
    claim.detailed_claim = SentRecord.objects.create(project=project, event=practice, kind=SentRecord.Kind.CLAIM, title="Detailed claim: hoarding damage", sent_on=today - timedelta(days=50), marked_by=user)
    claim.save()
    issues.ensure_due_dates(claim, user)  # Interim claims due, as the effects continue.
    repaired = record("Hoarding repaired and handed back", "The damaged hoarding panels were replaced and the footpath reopened today.", 1)
    suggestions.propose(practice, T.EFFECTS_ENDED, sources=_source(repaired), issue=claim, ai_values={"ended_on": repaired.occurred_at.date().isoformat()},
                        reason="The hoarding is repaired, so the effects may have ended.")
    agreed = record("Engineer's determination — hoarding claim", "The Engineer agrees the extension of time claimed for the hoarding damage.", 1)
    suggestions.propose(practice, T.SETTLED_CHECK, sources=_source(agreed), issue=claim, ai_values={"outcome": "claim_agreed"},
                        reason="The Engineer agreed the claim, so this may be settled.")

    sent_letter = record("Letter: notice of delay to hoarding works", "We write to notify you of a delay to the hoarding works on Al Reem Street.", 2)
    suggestions.propose(practice, T.MARK_SENT, sources=_source(sent_letter), ai_values={"sent_on": sent_letter.occurred_at.date().isoformat()},
                        payload={"kind": "notice"}, reason="This letter looks like the notice going out.")

    closed = services.create_event(user, project, title=EXTRA_EVENTS[1])
    later = services.create_manual_item(user, project, "Access road closed again", "The access road was closed again this morning for utility works.", today - timedelta(days=1))
    services.file_item(user, later, [closed])
    closed.status = Event.Status.CLOSED
    closed.save(update_fields=["status"])
    suggestions.propose(closed, T.REOPEN_EVENT, sources=_source(later), reason="The road was closed again after the event was closed.")

    # A finished event: effects ended, so the final claim is next.
    slab = services.create_event(user, project, title=EXTRA_EVENTS[2])
    pour = services.create_manual_item(user, project, "Concrete supply stopped — Level 3 pour", "The ready-mix plant stopped supply for the Level 3 pour.", today - timedelta(days=70))
    services.file_item(user, pour, [slab])
    final = Issue.objects.create(project=project, event=slab, kind=Issue.Kind.NOTICE, started_by=user, wants_claim=True,
                                 aware_on=today - timedelta(days=70), aware_confirmed=True)
    final.notice = SentRecord.objects.create(project=project, event=slab, kind=SentRecord.Kind.NOTICE, title="Notice: Level 3 pour", sent_on=today - timedelta(days=65), marked_by=user)
    final.detailed_claim = SentRecord.objects.create(project=project, event=slab, kind=SentRecord.Kind.CLAIM, title="Detailed claim: Level 3 pour", sent_on=today - timedelta(days=30), marked_by=user)
    final.save()
    milestones.add(user, slab, "effects_ended", today - timedelta(days=5))

    # A claim waiting on a late reply, and one whose detailed claim is near.
    waiting = Issue.objects.create(project=project, event=practice, kind=Issue.Kind.QUESTION, started_by=user)
    waiting.rfi = SentRecord.objects.create(project=project, event=practice, kind=SentRecord.Kind.RFI, title="RFI-29 footpath levels", sent_on=today - timedelta(days=40), marked_by=user)
    waiting.save()
    Deadline.objects.create(event=practice, issue=waiting, action="Reply to the RFI", start_date=today - timedelta(days=40), period_days=14,
                            confirmed_by=user, contract_rule="rfi_reply")
    gw.wants_claim = True
    gw.save()  # The detailed claim on the groundwater event is now the next step...
    gw.deadlines.filter(contract_rule="detailed_claim").update(start_date=today - timedelta(days=35))
    for deadline in gw.deadlines.filter(contract_rule="detailed_claim"):
        deadline.save()  # ...due within the fortnight, so it shows as a card.
    wants = Issue.objects.create(project=project, event=crane, kind=Issue.Kind.NOTICE, started_by=noor,
                                 aware_on=breakdown.occurred_at.date(), aware_confirmed=True)
    wants.notice = SentRecord.objects.create(project=project, event=crane, kind=SentRecord.Kind.NOTICE, title="Notice: TC-1 breakdown", sent_on=today - timedelta(days=1), marked_by=noor)
    wants.save()  # "Do you want to claim?"

    # Payments: November due, IPC 7 certified short with refused work and no tax invoice, older months late or paid.
    statement7, ipc7_cert = _item(project, "Interim Statement No. 7"), _item(project, "Interim Payment Certificate No. 7")
    seven = Payment.objects.create(project=project, month=payments.month_start(payments.month_start(statement7.occurred_at.date()) - timedelta(days=1)))
    _sent(noor, statement7, SentRecord.Kind.STATEMENT, payment=seven, title="Interim Statement No. 7")
    seven.asked_amount = Decimal("4850000")
    seven.save()
    payments.record_ipc(noor, seven, ipc7_cert.occurred_at.date(), "3920000",
                        [{"kind": "refused", "amount": "610000"}, {"kind": "refused", "amount": "320000"}])
    seven.event = ipc7
    seven.save(update_fields=["event"])
    this_month = payments.month_start(today)

    def months_back(count):
        month = this_month
        for _ in range(count):
            month = payments.month_start(month - timedelta(days=1))
        return month

    # Five months back: certified, invoiced, part paid, and now late.
    late = Payment.objects.create(project=project, month=months_back(5), asked_amount=Decimal("3600000"))
    SentRecord.objects.create(project=project, payment=late, kind=SentRecord.Kind.STATEMENT, title="Interim Statement No. 5", sent_on=late.month + timedelta(days=37), marked_by=user)
    payments.record_ipc(user, late, late.month + timedelta(days=60), "3400000", [{"kind": "retention", "amount": "180000"}])
    SentRecord.objects.create(project=project, payment=late, kind=SentRecord.Kind.INVOICE, title="Tax invoice No. 5", sent_on=late.month + timedelta(days=61), marked_by=user)
    payments.record_receipt(user, late, today - timedelta(days=10), "1000000")
    # Four months back: the statement went out, and the IPC is late.
    waiting_ipc = Payment.objects.create(project=project, month=months_back(4), asked_amount=Decimal("2900000"))
    SentRecord.objects.create(project=project, payment=waiting_ipc, kind=SentRecord.Kind.STATEMENT, title="Interim Statement No. 6", sent_on=today - timedelta(days=40), marked_by=user)
    run_checks(project)  # Adds the cards worked out by code, and this month's and last month's payments.
    # Payment emails in your mailbox: the statement going out, the IPC arriving, and money in.
    october = Payment.objects.filter(project=project, month=payments.month_start(payments.month_start(today) - timedelta(days=1))).first()
    def filed(title, body, days_ago):
        item = services.create_manual_item(user, project, title, body, today - timedelta(days=days_ago))
        services.file_item(user, item, [ipc7])
        return item

    statement8 = filed("Interim Statement No. 8", "Please find attached Interim Statement No. 8.", 2)
    if october and payments.statement(october) is None:
        suggestions.propose(None, T.STATEMENT_SENT, sources=_source(statement8, 6), payment=october,
                            ai_values={"sent_on": statement8.occurred_at.date().isoformat()}, reason="This looks like the statement for last month.")
    certificate = filed("Interim Payment Certificate No. 6", "IPC 6 is certified as attached.", 3)
    suggestions.propose(None, T.IPC_RECEIVED, sources=_source(certificate, 6), payment=waiting_ipc,
                        ai_values={"certified_on": certificate.occurred_at.date().isoformat()}, reason="This looks like the IPC for Statement No. 6.")
    remittance = filed("Remittance advice — IPC 5", "Payment of AED 1,000,000 was made today against IPC 5.", 10)
    suggestions.propose(None, T.PAYMENT_RECEIVED, sources=_source(remittance, 6), payment=late,
                        ai_values={"received_on": remittance.occurred_at.date().isoformat(), "amount": "1000000.00"}, reason="This looks like a payment against IPC 5.")
    return PaymentLine.objects.filter(payment__project=project).count()
