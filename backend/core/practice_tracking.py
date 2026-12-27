"""Practice data for contract dates, issues, the trail, payments and one suggestion card of every kind.

Added by seed_practice after the practice emails. Cards the AI would make are made here directly, quoting the practice
records and contract word for word, so every card can be tried without an OpenAI key. The practice seed guide
describes each one.
"""
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from contracts.search import current_chunks
from core import practice_disputes, practice_paths, practice_variations
from core.demo_data import DETAILED_42, NOTICE_28, PAYMENT_56
from records import services
from records.quotes import quote_in
from records.models import AISuggestion, Event, Item
from tracking import issues, milestones, payments, suggestions
from tracking.checks import run_checks
from tracking.models import ContractDate, ContractReading, Issue, Payment, PaymentLine, SentRecord
from tracking.rules import BY_KEY

ACCESS = "Failure to do so entitles the Contractor to an extension of time and Cost plus profit"  # Sub-Clause 2.1.
LATE_ANSWER = "If the Works are likely to be delayed by the Employer's failure to issue a necessary drawing or instruction"  # 1.9.
T = AISuggestion.Type

# Events added for practice cards, beyond the practice emails' own events.
EXTRA_EVENTS = [
    "Hoarding damage on Al Reem Street (practice cards)", "Site access road closure (practice, closed)", "Level 3 slab pour delay (practice)",
    "South laydown area not handed over (practice)", "Gate 4 detour, claim agreed (practice)",
    "Crane exclusion zone near the school, in dispute (practice)",
    "Road closed for utility works, claim rejected (practice)",
    *practice_variations.TITLES,
    *practice_paths.FIRST_EVENTS,
]

# The practice contract's own words, for the periods it sets.
STATEMENT_MONTHLY = "submit a Statement in six copies to the Engineer after the end of each month"
IPC_28 = "within 28 days after receiving a Statement"
VERBAL_2 = "oral instructions shall be confirmed in writing within two (2) Business Days"
VARIATION_PROPOSAL = "the Contractor shall respond with a description of the proposed work and a programme"
VARIATION_REPLY = "The Engineer shall respond with approval, disapproval or comments"
TALKS_30 = "cannot be settled amicably within thirty (30) days of a Party's written notice of dispute"
SUSPEND_21 = "after giving not less than 21 days' notice, suspend work"
TERMINATE_14 = "The Contractor may terminate the Contract, after giving 14 days' notice"

# (rule, state, days, counted from, quote in the contract or "", accepted). Every number is one the practice contract
# gives. Where it's silent the row says so, as the AI's reading would, and nothing is made up.
CONTRACT_DATES = [
    ("notice", "period", 28, "aware", NOTICE_28, True),
    ("detailed_claim", "period", 42, "aware", DETAILED_42, True),
    ("interim_claims", "not_found", None, "previous_claim", "", True),
    ("final_claim", "not_found", None, "effects_ended", "", True),
    ("engineer_reply", "not_found", None, "claim_received", "", True),
    ("rfi_reply", "not_found", None, "rfi_sent", "", True),
    ("monthly_statement", "no_fixed_period", None, "month_end", STATEMENT_MONTHLY, True),
    ("ipc", "period", 28, "statement_received", IPC_28, True),
    ("tax_invoice", "not_found", None, "ipc_certified", "", True),
    ("payment", "period", 56, "statement_received", PAYMENT_56, True),
    ("verbal_confirmation", "period", 2, "instructed", VERBAL_2, True),
    ("variation_price", "no_fixed_period", None, "instructed", VARIATION_PROPOSAL, True),
    ("variation_reply", "no_fixed_period", None, "price_sent", VARIATION_REPLY, False),
    ("dispute_raise", "not_found", None, "claim_rejected", "", True),
    ("dispute_decision", "not_found", None, "dispute_raised", "", True),
    ("dispute_objection", "not_found", None, "dispute_decided", "", True),
    ("dispute_talks", "period", 30, "dispute_raised", TALKS_30, True),
    ("suspension_notice", "period", 21, "notice_sent", SUSPEND_21, True),
    ("termination_notice", "period", 14, "notice_sent", TERMINATE_14, False),
]

WORKING_DAYS = {"verbal_confirmation"}  # The contract says Business Days.

PAID_MONTHS = [
    (4, "3450000", "3250000", 9, 24), (3, "3300000", "3050000", -3, 18), (2, "3100000", "2900000", 5, 12), (1, "2950000", "2800000", 0, -2),
]


def _chunk(project, quote):
    return next((chunk for chunk in current_chunks(project) if quote_in(chunk.text, quote)), None) if quote else None


def _clause(project, quote):
    chunk = _chunk(project, quote)
    if chunk is None:
        return {}
    label = f"{chunk.part.name if chunk.part else ''}, {chunk.heading}".strip(", ")
    return {"chunk_id": str(chunk.pk), "label": label[:300], "quote": quote}


def contract_dates(user, project):
    for rule, state, days, start, quote, confirmed in CONTRACT_DATES:
        chunk = _chunk(project, quote)
        values = {"state": state, "period_days": days, "day_basis": "working" if rule in WORKING_DAYS else "calendar", "counted_from": start}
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
    # The dates are filled in here, so the contract isn't also waiting to be read. Settings can still read it again.
    ContractReading.objects.update_or_create(project=project, defaults={"state": ContractReading.State.DONE, "started_at": timezone.now(), "rules": list(BY_KEY)})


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
    groundwater, ei044 = events["groundwater"], events["ei044"]
    seven = events["ipc7"].payment

    # Groundwater: the notice went out and you're claiming, so the fully detailed claim is next.
    site, notice = _item(project, "Building D excavation — groundwater at -4.2 m"), _item(project, "Notice under Sub-Clauses 4.12 and 20.1 — groundwater at Building D")
    gw = Issue.objects.create(project=project, event=groundwater, kind=Issue.Kind.NOTICE, started_by=user, wants_claim=True,
                              aware_on=site.occurred_at.date())
    gw.notice = _sent(user, notice, SentRecord.Kind.NOTICE, event=groundwater)
    gw.save()
    issues.ensure_due_dates(gw, user)

    # The Employer hasn't handed over part of the Site, so a notice is suggested. The TC-1 breakdown gets none: it's
    # BuildCo's own crane, and a contractor carries the risk of its own plant.
    laydown = services.create_event(user, project, title=EXTRA_EVENTS[3], type="access_delay", description="SAMA's landscaping contractor is still using the south laydown area.")
    held = services.create_manual_item(user, project, "South laydown area still occupied", "SAMA's landscaping contractor is still in the south laydown area, "
                                       "which was due to us on Monday. Formwork deliveries for Building C have nowhere to go.", today - timedelta(days=6))
    services.file_item(user, held, [laydown])
    suggestions.propose(laydown, T.NOTICE_NEEDED, sources=_source(held, 11), clause=_clause(project, NOTICE_28),
                        ai_values={"aware_on": held.occurred_at.date().isoformat()}, payload={"cause": "employer", "entitlement": _clause(project, ACCESS)},
                        reason="The Employer hasn't given you this part of the Site, which holds up Building C.")

    # EI-044: the instruction leaves the membrane detail unclear, so an RFI is suggested.
    instruction = _item(project, "Engineer's Instruction EI-044 — podium waterproofing")
    suggestions.propose(ei044, T.RFI_NEEDED, sources=[{"item_id": str(instruction.pk), "quote": "replace the specified bituminous membrane on the podium deck"}],
                        reason="The instruction doesn't say how the new membrane meets the existing upstands.")
    # Its notice went out too, so "Do you want to claim?" comes next, and the date you became aware is two days out.
    variation = Issue.objects.create(project=project, event=ei044, kind=Issue.Kind.NOTICE, started_by=user,
                                     aware_on=today - timedelta(days=10), aware_confirmed=True)
    variation.notice = SentRecord.objects.create(project=project, event=ei044, kind=SentRecord.Kind.NOTICE, title="Notice: EI-044 podium waterproofing",
                                                 sent_on=today - timedelta(days=9), marked_by=user)
    variation.save()
    issues.ensure_due_dates(variation, user)
    suggestions.propose(ei044, T.OUT_OF_DATE, sources=[{"item_id": str(instruction.pk), "quote": "you are instructed to replace the specified bituminous membrane"}],
                        issue=variation, reason="The instruction arrived two days before the date Threadline holds.",
                        changes=[{"field": "aware_on", "label": "Became aware", "current": variation.aware_on.isoformat(),
                                  "proposed": instruction.occurred_at.date().isoformat()}])

    # Something you added yourself, which the contract says nothing about.
    services.add_deadline(user, ei044, action="Proposal for EI-044", start_date=instruction.occurred_at.date(), period_days=21, source_item=instruction)

    # A practice event holding the cards that need an issue at a later step.
    practice = services.create_event(user, project, title=EXTRA_EVENTS[0], type="other", type_name="Damage by others",
                                     description="A practice event with one card for each later step.")

    def record(title, body, days_ago, sent=False):
        item = services.create_manual_item(user, project, title, body, today - timedelta(days=days_ago))
        services.file_item(user, item, [practice])
        return item

    late_answer = record("RFI-31 answer — hoarding line", "The hoarding line is confirmed as shown on drawing HG-02, answered 26 days after the RFI.", 3)
    rfi = Issue.objects.create(project=project, event=practice, kind=Issue.Kind.QUESTION, started_by=user)
    rfi.rfi = SentRecord.objects.create(project=project, event=practice, kind=SentRecord.Kind.RFI, title="RFI-31 hoarding line", sent_on=today - timedelta(days=29), marked_by=user)
    rfi.save()
    suggestions.propose(practice, T.RFI_ANSWERED, sources=_source(late_answer, 10), issue=rfi, ai_values={"answered_on": late_answer.occurred_at.date().isoformat()},
                        reason="This email answers RFI-31.")
    suggestions.propose(practice, T.LATE_ANSWER_NOTICE, sources=_source(late_answer), clause=_clause(project, NOTICE_28),
                        payload={"cause": "engineer", "entitlement": _clause(project, LATE_ANSWER)},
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

    closed = services.create_event(user, project, title=EXTRA_EVENTS[1], type="access_delay")
    later = services.create_manual_item(user, project, "Access road closed again", "The access road was closed again this morning for utility works.", today - timedelta(days=1))
    services.file_item(user, later, [closed])
    closed.status = Event.Status.CLOSED
    closed.save(update_fields=["status"])
    suggestions.propose(closed, T.REOPEN_EVENT, sources=_source(later), reason="The road was closed again after the event was closed.")

    # A finished event: effects ended, so the final claim is next.
    slab = services.create_event(user, project, title=EXTRA_EVENTS[2], type="other", type_name="Supply stopped")
    pour = services.create_manual_item(user, project, "Concrete supply stopped — Level 3 pour", "The ready-mix plant stopped supply for the Level 3 pour.", today - timedelta(days=70))
    services.file_item(user, pour, [slab])
    final = Issue.objects.create(project=project, event=slab, kind=Issue.Kind.NOTICE, started_by=user, wants_claim=True,
                                 aware_on=today - timedelta(days=70), aware_confirmed=True)
    final.notice = SentRecord.objects.create(project=project, event=slab, kind=SentRecord.Kind.NOTICE, title="Notice: Level 3 pour", sent_on=today - timedelta(days=65), marked_by=user)
    final.detailed_claim = SentRecord.objects.create(project=project, event=slab, kind=SentRecord.Kind.CLAIM, title="Detailed claim: Level 3 pour", sent_on=today - timedelta(days=30), marked_by=user)
    final.save()
    milestones.add(user, slab, "effects_ended", today - timedelta(days=5))

    # A claim the Engineer agreed. Its money goes in the next statement due.
    detour = services.create_event(user, project, title=EXTRA_EVENTS[4], type="access_delay", description="The Employer moved the site entrance, so deliveries took a longer route.")
    moved = services.create_manual_item(user, project, "Site entrance moved to Gate 4", "SAMA moved the site entrance to Gate 4 this morning.", today - timedelta(days=95))
    decision = services.create_manual_item(user, project, "Engineer's determination, Gate 4 detour", "The Engineer agrees AED 145,000 and 6 days for the Gate 4 detour.", today - timedelta(days=4))
    for item in (moved, decision):
        services.file_item(user, item, [detour])
    won = Issue.objects.create(project=project, event=detour, kind=Issue.Kind.NOTICE, started_by=user, wants_claim=True,
                               aware_on=today - timedelta(days=95), aware_confirmed=True)
    won.notice = SentRecord.objects.create(project=project, event=detour, kind=SentRecord.Kind.NOTICE, title="Notice: Gate 4 detour", sent_on=today - timedelta(days=90), marked_by=user)
    won.detailed_claim = SentRecord.objects.create(project=project, event=detour, kind=SentRecord.Kind.CLAIM, title="Detailed claim: Gate 4 detour", sent_on=today - timedelta(days=58), marked_by=user)
    won.save()
    issues.record_agreed(user, won, 6, "145000")
    issues.settle(user, won, Issue.Outcome.CLAIM_AGREED, today - timedelta(days=4))

    # A question nobody has answered. The contract sets no time for it, so it's never late, but it's time to chase it.
    waiting = Issue.objects.create(project=project, event=practice, kind=Issue.Kind.QUESTION, started_by=user)
    waiting.rfi = SentRecord.objects.create(project=project, event=practice, kind=SentRecord.Kind.RFI, title="RFI-29 footpath levels", sent_on=today - timedelta(days=40),
                                            chase_on=today, marked_by=user)
    waiting.save()
    practice_variations.seed(user, project, events)
    practice_disputes.seed(user, project, _clause)
    # Payments. IPC 7: certified short, with refused work and no tax invoice yet.
    statement7, ipc7_cert = _item(project, "Interim Statement No. 7"), _item(project, "Interim Payment Certificate No. 7")
    _sent(noor, statement7, SentRecord.Kind.STATEMENT, payment=seven, title="Interim Statement No. 7")
    seven.asked_amount = Decimal("4850000")
    seven.save()
    payments.record_ipc(noor, seven, ipc7_cert.occurred_at.date(), "3920000",
                        [{"kind": "refused", "amount": "610000"}, {"kind": "refused", "amount": "320000"}])

    def before(month):
        return payments.month_start(month - timedelta(days=1))

    # Two months before it: certified, invoiced, part paid, and now late.
    six = before(seven.month)
    late = Payment.objects.create(project=project, month=before(six), asked_amount=Decimal("3600000"))
    SentRecord.objects.create(project=project, payment=late, kind=SentRecord.Kind.STATEMENT, title="Interim Statement No. 5", sent_on=late.month + timedelta(days=37), marked_by=user)
    payments.record_ipc(user, late, late.month + timedelta(days=60), "3400000", [{"kind": "retention", "amount": "200000"}])
    SentRecord.objects.create(project=project, payment=late, kind=SentRecord.Kind.INVOICE, title="Tax invoice No. 5", sent_on=late.month + timedelta(days=61), marked_by=user)
    late.invoice_number, late.invoice_amount = "TI-005", Decimal("3570000")  # With 5% VAT.
    late.save()
    # The four months before that, all paid, so payment health has a history to show. Each: statement number, asked,
    # certified, then days early (-) or late against the 28 days for the IPC and the 56 for the money.
    month = late.month
    for number, asked, certified, ipc_days, paid_days in PAID_MONTHS:
        month = before(month)
        done = Payment.objects.create(project=project, month=month, asked_amount=Decimal(asked))
        sent = month + timedelta(days=37)
        SentRecord.objects.create(project=project, payment=done, kind=SentRecord.Kind.STATEMENT, title=f"Interim Statement No. {number}", sent_on=sent, marked_by=user)
        certified_on, paid_on = sent + timedelta(days=28 + ipc_days), sent + timedelta(days=56 + paid_days)
        payments.record_ipc(user, done, certified_on, certified, [{"kind": "retention", "amount": str(Decimal(asked) - Decimal(certified))}])
        SentRecord.objects.create(project=project, payment=done, kind=SentRecord.Kind.INVOICE, title=f"Tax invoice No. {number}", sent_on=certified_on + timedelta(days=1), marked_by=user)
        done.invoice_number, done.invoice_amount = f"TI-00{number}", (Decimal(certified) * Decimal("1.05")).quantize(Decimal("0.01"))
        payments.record_receipt(user, done, paid_on, done.invoice_amount)
        done.closed_by, done.closed_on = user, paid_on
        done.save()
    # The month before the one waiting for its tax invoice: the statement went out, and the IPC is late.
    waiting_ipc = Payment.objects.create(project=project, month=six, asked_amount=Decimal("2900000"))
    SentRecord.objects.create(project=project, payment=waiting_ipc, kind=SentRecord.Kind.STATEMENT, title="Interim Statement No. 6", sent_on=six + timedelta(days=37), marked_by=user)
    run_checks(project)  # Adds the cards worked out by code, and this month's and last month's payments.
    # Records on their own payments, each asking about the step it looks like.
    last_month = Payment.objects.filter(project=project, month=before(payments.month_start(today))).first()

    def filed(payment, title, body, days_ago):
        item = services.create_manual_item(user, project, title, body, today - timedelta(days=days_ago))
        services.file_item(user, item, [payment.file])
        return item

    if last_month and payments.statement(last_month) is None:
        statement8 = filed(last_month, "Interim Statement No. 8", "Please find attached Interim Statement No. 8 for AED 3,150,000.", 2)
        suggestions.propose(None, T.STATEMENT_SENT, sources=_source(statement8), payment=last_month,
                            ai_values={"sent_on": statement8.occurred_at.date().isoformat()}, reason=payments.why_matched(last_month, statement8, "statement"))
    certificate = filed(waiting_ipc, "Interim Payment Certificate No. 6", "IPC 6 is certified at AED 2,470,000, after AED 290,000 retention. AED 140,000 of blockwork is not certified until it is re-measured.", 3)
    suggestions.propose(None, T.IPC_RECEIVED, sources=_source(certificate), payment=waiting_ipc,
                        ai_values={"certified_on": certificate.occurred_at.date().isoformat()}, reason=payments.why_matched(waiting_ipc, certificate, "ipc"))
    remittance = filed(late, "Remittance advice — IPC 5", "Payment of AED 1,000,000 was made today against IPC 5.", 10)
    suggestions.propose(None, T.PAYMENT_RECEIVED, sources=_source(remittance), payment=late,
                        ai_values={"received_on": remittance.occurred_at.date().isoformat()}, reason=payments.why_matched(late, remittance, "receipt"))
    return PaymentLine.objects.filter(payment__project=project).count()
