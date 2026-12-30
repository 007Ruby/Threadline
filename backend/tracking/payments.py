"""Monthly payments: made from the confirmed statement date, moved on by what's recorded, never typed into a status.

Due dates come from contract dates, each counted from whatever the contract counts it from: many contracts count
payment from the Engineer receiving the IPA, not from the IPC. A rule nobody has confirmed gives no date, said
in words. Nothing here calls the AI.
"""
import re
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from audit.services import record_audit
from core import confirm
from records import services as record_services
from tracking import contract_dates, guards
from records.models import ItemEventLink
from records.visibility import link_shared
from tracking.models import ContractDate, Milestone, Payment, PaymentLine, PaymentReceipt, SentRecord
from tracking.reading import number_in

DEDUCTIONS = [k for k in PaymentLine.Kind.values if k != PaymentLine.Kind.REFUSED]
ZERO = Decimal("0")


def month_start(day):
    return day.replace(day=1)


def month_end(month):
    return (month.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)


def _starts(payment):
    """The dates a period can count from, for this payment. A missing one means the clock hasn't started."""
    sent, tax_invoice = statement(payment), invoice(payment)
    return {
        "month_end": month_end(payment.month),
        "statement_sent": sent.sent_on if sent else None,
        # Until someone records when they received it, the day it was sent stands in.
        "statement_received": (sent.received_on or sent.sent_on) if sent else None,
        "ipc_certified": payment.certified_on,
        "ipc_received": payment.certified_on,
        "invoice_sent": tax_invoice.sent_on if tax_invoice else None,
    }


# What each due date usually counts from, for a contract date saved without saying.
USUAL_START = {"monthly_statement": "month_end", "ipc": "statement_received", "payment": "statement_received"}


def explain(payment, rule):
    """How one due date is worked out: the date, what it counts from, and the contract's words. None if it can't be."""
    return contract_dates.count(payment.project, rule, _starts(payment), USUAL_START[rule])


def start_of(payment, rule):
    """The day a period counts from for this payment, or None while its clock hasn't started."""
    date = ContractDate.objects.filter(project=payment.project, rule=rule).first()
    return _starts(payment).get((date.counted_from if date else "") or USUAL_START[rule])


def statement(payment):
    return payment.sent_records.filter(kind=SentRecord.Kind.STATEMENT).order_by("sent_on").first()


def invoice(payment):
    return payment.sent_records.filter(kind=SentRecord.Kind.INVOICE).order_by("sent_on").first()


def received(payment):
    return sum((r.amount for r in payment.receipts.all()), ZERO)


# VAT is added to construction work in the UAE and stated on the tax invoice. Elsewhere the person types the total.
VAT_RATES = {"AED": Decimal("0.05")}


def owed(payment):
    """What the Employer owes for this payment: the tax invoice with its VAT, or the amount certified until there is one."""
    return payment.invoice_amount if payment.invoice_amount is not None else payment.certified_amount


def with_vat(payment):
    """The total a tax invoice for the certified amount usually comes to. Only ever a starting figure in the form."""
    if payment.certified_amount is None:
        return None
    return (payment.certified_amount * (1 + VAT_RATES.get(payment.project.currency, ZERO))).quantize(Decimal("0.01"))


def owed_words(payment, money):
    """Why the amount owed isn't the amount certified: the invoice adds VAT. Empty when the two are the same."""
    certified, total = payment.certified_amount, payment.invoice_amount
    if certified is None or total is None or total == certified:
        return ""
    if total == with_vat(payment):
        return f"{money(payment, certified)} certified, plus {VAT_RATES[payment.project.currency]:.0%} VAT. "
    return f"{money(payment, certified)} certified, and the tax invoice says {money(payment, total)}. "


def invoice_words(payment):
    """For the chatbot and the drafts: the invoice's number and total, or that there isn't one."""
    if invoice(payment) is None:
        return "no tax invoice sent"
    total = f" for {payment.invoice_amount} including VAT" if payment.invoice_amount is not None else ""
    return f"tax invoice {payment.invoice_number}".strip() + total


RULE_FOR_DUE = {"statement": "monthly_statement", "ipc": "ipc", "payment": "payment"}


def due_dates(payment):
    return {key: (explain(payment, rule) or {}).get("due") for key, rule in RULE_FOR_DUE.items()}


def money_due(payment):
    """When the Employer has to pay, without working out the other dates."""
    return (explain(payment, "payment") or {}).get("due")


RULE_FOR_STAGE = {"statement_due": "monthly_statement", "waiting_ipc": "ipc", "tax_invoice": "payment", "waiting_payment": "payment"}


def stage(payment):
    if payment.closed_on:
        return "paid"
    if statement(payment) is None:
        return "statement_due"
    if payment.certified_on is None:
        return "waiting_ipc"
    if invoice(payment) is None and not payment.invoice_not_needed:
        return "tax_invoice"
    return "waiting_payment"


def status(payment, today=None):
    """One plain word or phrase for the row. Worked out, never edited."""
    today = today or timezone.localdate()
    current, due = stage(payment), due_dates(payment)
    paid = received(payment)
    if current == "paid":
        return "Paid"
    if current == "waiting_payment" or (current == "tax_invoice" and payment.certified_amount):
        if due["payment"] and due["payment"] < today and paid < (owed(payment) or ZERO):
            return "Overdue"
        if paid > ZERO:
            return "Part paid"
        return "Waiting for payment" if current == "waiting_payment" else "Certified, no tax invoice"
    if current == "waiting_ipc":
        return "IPC late" if due["ipc"] and due["ipc"] < today else "Waiting for the IPC"
    if due["statement"] is None:
        return "IPA not sent"
    return "IPA overdue" if due["statement"] < today else "IPA due"


def overdue_amount(payment, today=None):
    today = today or timezone.localdate()
    due = money_due(payment)
    if payment.closed_on or not payment.certified_amount or due is None or due >= today:
        return ZERO
    return max(owed(payment) - received(payment), ZERO)


def unexplained(payment):
    """What was asked for but neither certified nor explained. Zero when it adds up, or when an amount isn't known."""
    if payment.asked_amount is None or payment.certified_amount is None:
        return ZERO
    left_out = sum((line.amount for line in payment.lines.all()), ZERO)
    return max(payment.asked_amount - payment.certified_amount - left_out, ZERO)


def agreed_to_ask_for(payment):
    """Claims agreed, or won in a dispute, for money that no IPA has asked for yet. They go in the next IPA due, and only there."""
    from tracking.models import DISPUTE_OUTCOMES, Issue

    if next_to_send(payment.project) != payment:
        return []
    return list(Issue.objects.filter(project=payment.project, agreed_amount__gt=0, asked_for_in__isnull=True, event__binned_at__isnull=True)
                .filter(Q(outcome__in=[Issue.Outcome.CLAIM_AGREED, *DISPUTE_OUTCOMES]) | Q(rejection_disputed=True, outcome="")).select_related("event").order_by("created_at"))


def next_to_send(project):
    """The earliest IPA nobody has sent yet. Everything still to ask for goes there, and only there."""
    waiting = Payment.objects.filter(project=project, closed_on__isnull=True).exclude(sent_records__kind=SentRecord.Kind.STATEMENT)
    return waiting.order_by("month").first()


def left_out(payment):
    """Work an earlier IPC left out that someone chose to ask for again, until an IPA that includes it has gone out."""
    if next_to_send(payment.project) != payment:
        return []
    lines = PaymentLine.objects.filter(payment__project=payment.project, payment__month__lt=payment.month, kind=PaymentLine.Kind.REFUSED, decision=PaymentLine.Decision.ASK_LATER)
    return [line for line in lines.select_related("payment", "asked_again_in").order_by("payment__month") if line.asked_again_in is None or statement(line.asked_again_in) is None]


def not_certified(payment):
    """Earlier months whose IPA went out with no IPC back. An IPA covers all work to date, so this one asks for them too."""
    earlier = Payment.objects.filter(project=payment.project, month__lt=payment.month, certified_on__isnull=True, closed_on__isnull=True, sent_records__kind=SentRecord.Kind.STATEMENT)
    return list(earlier.distinct().order_by("month"))


def still_owed(payment, today=None):
    """Earlier months certified and overdue, each with how much. Never asked for again: the Employer already owes them."""
    earlier = Payment.objects.filter(project=payment.project, month__lt=payment.month, closed_on__isnull=True, certified_amount__gt=0).order_by("month")
    return [(p, late) for p in earlier if (late := overdue_amount(p, today))]


# What a contract calls interest on a late payment, with the words around it. Only this contract's own words count.
INTEREST = re.compile(r"(?:entitled to|receive|pay|payable|bear)\b[^;]{0,80}?\b(?:financing charges?|finance charges?|interest)\b[^;.]{0,140}?\b(?:overdue|late|unpaid|delayed|outstanding)\b[^;.,]*", re.I)


REFUSES = re.compile(r"\b(?:not|no|never|without)\b[^.;]{0,60}$", re.I)  # "shall not be entitled to interest".


def allows_interest(text):
    """The words that allow interest on a late payment, or ""."""
    return next((m.group(0) for m in INTEREST.finditer(text) if not REFUSES.search(text[:m.start()])), "")


def interest_clause(project):
    """Where the contract allows interest on late payment: {"chunk_id", "label", "quote"}, or None. No AI."""
    from contracts.search import current_chunks

    for chunk in current_chunks(project).order_by("part__precedence_rank", "part__position", "position"):
        found = allows_interest(" ".join(chunk.text.split()))
        if found:
            return {"chunk_id": str(chunk.pk), "label": f"{chunk.part.name if chunk.part else 'Contract'}, {chunk.heading}"[:300], "quote": found[:300]}
    return None


def paid_late(payment, today=None):
    """Whether money for this month came in after it was due, or still hasn't."""
    due = money_due(payment)
    if due is None or not payment.certified_amount:
        return False
    return any(receipt.received_on > due for receipt in payment.receipts.all()) or (due < (today or timezone.localdate()) and received(payment) < owed(payment))


def interest_to_ask_for(payment):
    """Months paid late whose interest no IPA has asked for, when the contract allows it. Offered on the next IPA only."""
    if next_to_send(payment.project) != payment or not interest_clause(payment.project):
        return []
    earlier = Payment.objects.filter(project=payment.project, month__lt=payment.month, interest_not_wanted=False, interest_asked_in=None, certified_amount__gt=0).order_by("month")
    return [p for p in earlier if paid_late(p)]


@transaction.atomic
def ask_for_interest(actor, payment, late, included):
    """Say this IPA asks for interest on these late months, that nobody wants to, or take either back."""
    for month in late:
        if month.project_id != payment.project_id or month.month >= payment.month:
            raise ValidationError({"late_ids": "Choose earlier months."})
        month.interest_asked_in = payment if included is True else None
        month.interest_not_wanted = included is False
        month.save(update_fields=["interest_asked_in", "interest_not_wanted", "updated_at"])
    record_audit(actor, "payment.interest", payment, late=[str(month.month) for month in late], included=included)


@transaction.atomic
def claim_late(actor, payment):
    """Claim what a late IPC or a late payment cost you. It opens an event, linked here, that starts with a notice."""
    due, today = due_dates(payment), timezone.localdate()
    missed = due["payment"] if payment.certified_on else due["ipc"]
    if missed is None or missed >= today:
        raise ValidationError({"detail": "It isn't late yet."})
    what = "Late payment" if payment.certified_on else "Late IPC"
    return open_event(actor, payment, f"{what}: {payment.month:%B %Y}", aware_on=missed + timedelta(days=1), type_name=what)


def refused_amount(payment):
    """Refused work stays counted until a person accepts it, asks again later, or claims it in an event."""
    return sum((line.amount for line in undecided(payment)), ZERO)


def ensure_months(project, today=None):
    """Make this month's payment, and last month's. Never twice.

    It needs no deadline: only that the contract pays monthly, or that the project already has a payment.
    """
    monthly = ContractDate.objects.filter(project=project, rule="monthly_statement", confirmed_by__isnull=False).exclude(state__in=["", ContractDate.State.NOT_FOUND])
    if not monthly.exists() and not Payment.objects.filter(project=project).exists():
        return []
    today = today or timezone.localdate()
    this = month_start(today)
    made = []
    for month in (month_start(this - timedelta(days=1)), this):
        payment, created = Payment.objects.get_or_create(project=project, month=month)
        if created:
            record_audit(None, "payment.created", payment, company=project.company, month=str(month))
            made.append(payment)
    return made


def for_month(project, day):
    """The payment an IPA sent on this day is for: the month before, made if it's missing."""
    month = month_start(month_start(day) - timedelta(days=1))
    payment, _ = Payment.objects.get_or_create(project=project, month=month)
    return payment


def _amount(value, field="amount"):
    try:
        amount = Decimal(str(value))
    except Exception as error:
        raise ValidationError({field: "Enter an amount."}) from error
    if amount < 0 or amount > Decimal("999999999999"):
        raise ValidationError({field: "Enter an amount of zero or more."})
    return amount.quantize(Decimal("0.01"))


def keep(actor, payment, item):
    """File the email behind a payment step under the payment, beside anywhere it's already filed.

    Only its owner decides where an email is filed, so someone else's stays where it is.
    """
    if item is None or item.owner_id != actor.pk:
        return
    links = item.event_links.filter(unlinked_at__isnull=True).select_related("event").order_by("linked_at")
    here = [link.event for link in links]
    if payment.file not in here:
        record_services.file_item(actor, item, [*here, payment.file])


@transaction.atomic
def record_statement(actor, payment, sent_on, amount=None, item=None):
    """The IPA went out. A second statement email for the same month moves nothing and adds nothing."""
    if statement(payment) is not None:
        return statement(payment)
    from tracking.sending import mark_sent

    again = [line.pk for line in left_out(payment)]  # Read before it's sent, as it's then no longer the next one.
    sent = mark_sent(actor, payment.project, kind=SentRecord.Kind.STATEMENT, title=f"IPA for {payment.month:%B %Y}",
                     sent_on=sent_on, item=item, payment=payment)
    keep(actor, payment, item)
    PaymentLine.objects.filter(pk__in=again).update(asked_again_in=payment)
    if amount is not None:
        payment.asked_amount = _amount(amount)
        payment.save(update_fields=["asked_amount", "updated_at"])
    return sent


@transaction.atomic
def statement_received(actor, payment, received_on):
    """When the Engineer received the IPA. Dates counted from it move with it."""
    sent = statement(payment)
    if sent is None:
        raise ValidationError({"detail": "Mark the IPA as sent first."})
    from tracking.sending import set_received

    return set_received(actor, sent, received_on)


@transaction.atomic
def record_ipc(actor, payment, certified_on, certified_amount, lines=(), item=None):
    """The IPC: the amount certified for payment, normal deductions, and any work the Engineer refused."""
    amount, sent = _amount(certified_amount, "certified_amount"), statement(payment)
    confirm.ask(actor, payment, [
        *guards.dates(payment.project, "it was certified", certified_on, sent.sent_on if sent else None, "your IPA went out"),
        guards.more_than(payment.project, amount, payment.asked_amount, "you asked for"), guards.same_ipc(payment, certified_on, amount)])
    payment.certified_on, payment.certified_amount = certified_on, amount
    payment.save(update_fields=["certified_on", "certified_amount", "updated_at"])
    keep(actor, payment, item)
    payment.sent_records.filter(kind=SentRecord.Kind.STATEMENT).update(chase_on=None)  # The reminder was for this IPC.
    # What someone already decided about refused work stays decided when another figure is corrected.
    decided = [(line.kind, line.amount, line.decision) for line in payment.lines.exclude(decision=PaymentLine.Decision.OPEN)]
    payment.lines.all().delete()
    for line in lines:
        if line.get("kind") not in PaymentLine.Kind.values:
            raise ValidationError({"lines": "Choose a deduction type from the list."})
        kind, amount = line["kind"], _amount(line.get("amount"))
        kept = next((d for d in decided if d[:2] == (kind, amount)), None)
        if kept:
            decided.remove(kept)
        PaymentLine.objects.create(payment=payment, kind=kind, amount=amount, decision=kept[2] if kept else PaymentLine.Decision.OPEN)
    Milestone.objects.filter(payment=payment, kind="certified", undone_at__isnull=True).update(undone_at=timezone.now())
    Milestone.objects.create(project=payment.project, payment=payment, kind="certified", on_date=certified_on, added_by=actor)
    record_audit(actor, "payment.certified", payment, amount=str(payment.certified_amount), lines=len(lines))
    _reopen_if_short(actor, payment)
    return payment


@transaction.atomic
def ask_for_agreed(actor, payment, issue, included):
    """Say the agreed money is in this month's IPA, or take that back."""
    issue.asked_for_in = payment if included else None
    issue.save(update_fields=["asked_for_in", "updated_at"])
    record_audit(actor, "payment.agreed_claim", payment, issue=str(issue.pk), amount=str(issue.agreed_amount), included=included)


@transaction.atomic
def explain_shortfall(actor, payment, kind):
    """Say why the rest wasn't certified. The amount is worked out here, so it always adds up."""
    amount = unexplained(payment)
    if kind not in PaymentLine.Kind.values:
        raise ValidationError({"kind": "Choose a reason from the list."})
    if not amount:
        raise ValidationError({"detail": "Everything you asked for is already explained."})
    line = PaymentLine.objects.create(payment=payment, kind=kind, amount=amount)
    record_audit(actor, "payment.shortfall_explained", payment, kind=kind, amount=str(amount))
    return line


@transaction.atomic
def record_invoice(actor, payment, sent_on, item=None, number="", amount=None):
    """The tax invoice went out. Called again, it corrects the number, the amount or the date."""
    if amount not in (None, ""):
        payment.invoice_amount = _amount(amount)
    payment.invoice_number = str(number or "").strip()[:50] or payment.invoice_number
    payment.save(update_fields=["invoice_amount", "invoice_number", "updated_at"])
    record_audit(actor, "payment.invoiced", payment, number=payment.invoice_number, amount=str(payment.invoice_amount), sent_on=str(sent_on))
    _reopen_if_short(actor, payment)
    sent = invoice(payment)
    if sent is not None:
        sent.sent_on = sent_on
        sent.save(update_fields=["sent_on", "updated_at"])
        return sent
    from tracking.sending import mark_sent

    keep(actor, payment, item)
    return mark_sent(actor, payment.project, kind=SentRecord.Kind.INVOICE, title=f"Tax invoice for {payment.month:%B %Y}",
                     sent_on=sent_on, item=item, payment=payment)


@transaction.atomic
def need_invoice(actor, payment, needed):
    """Some payments need no tax invoice. Saying so moves the payment on, and can be undone."""
    payment.invoice_not_needed = not needed
    payment.save(update_fields=["invoice_not_needed", "updated_at"])
    record_audit(actor, "payment.invoice_needed", payment, needed=needed)
    return payment


@transaction.atomic
def start_month(actor, project, month):
    """Add a payment by hand, such as an earlier month from before the project was in Threadline."""
    payment, created = Payment.objects.get_or_create(project=project, month=month_start(month))
    if created:
        record_audit(actor, "payment.created", payment, company=project.company, month=str(payment.month))
    return payment


@transaction.atomic
def record_receipt(actor, payment, received_on, amount, item=None):
    """Money in. A part payment keeps the payment open."""
    amount = _amount(amount)
    confirm.ask(actor, payment, [
        *guards.dates(payment.project, "it was paid", received_on, payment.certified_on, "it was certified"),
        guards.more_than(payment.project, amount, owed(payment) - received(payment) if payment.certified_amount is not None else None, "still owed"),
        guards.same_receipt(payment, received_on, amount)])
    receipt = PaymentReceipt.objects.create(payment=payment, amount=amount, received_on=received_on, added_by=actor)
    keep(actor, payment, item)
    record_audit(actor, "payment.received", payment, amount=str(receipt.amount), received_on=str(received_on))
    return receipt


@transaction.atomic
def close(actor, payment):
    """Ends only when the certified amount is in, and a person confirms it."""
    if payment.certified_amount is None or received(payment) < owed(payment):
        raise ValidationError({"detail": "It hasn't all been received yet."})
    payment.closed_by, payment.closed_on = actor, timezone.localdate()
    payment.save(update_fields=["closed_by", "closed_on", "updated_at"])
    Milestone.objects.create(project=payment.project, payment=payment, kind="paid", on_date=payment.closed_on, added_by=actor)
    record_audit(actor, "payment.closed", payment)
    return payment


@transaction.atomic
def decide_refused(actor, line, decision):
    """Accept the refusal, ask again later, or claim it in an event (made here, linked to the payment). "open" undoes it."""
    undoing = decision == PaymentLine.Decision.OPEN and line.decision != PaymentLine.Decision.EVENT
    if line.kind != PaymentLine.Kind.REFUSED or decision not in PaymentLine.Decision.values or (decision == "open" and not undoing):
        raise ValidationError({"decision": "Choose accept, ask again later or claim it."})
    line.decision = decision
    line.save(update_fields=["decision", "updated_at"])
    if decision == PaymentLine.Decision.EVENT:
        open_event(actor, line.payment, f"Refused work: {line.payment.month:%B %Y} payment")
    record_audit(actor, "payment.refused_decided", line.payment, decision=decision, amount=str(line.amount))
    return line


def claim_event(payment):
    """The event claiming this payment's refused work, unless it's been moved to the Bin."""
    return payment.event if payment.event_id and payment.event.binned_at is None else None


def undecided(payment):
    """Refused work nobody has decided about. Moving its claim to the Bin puts the question back."""
    waiting = [PaymentLine.Decision.OPEN] + ([] if claim_event(payment) else [PaymentLine.Decision.EVENT])
    return payment.lines.filter(kind=PaymentLine.Kind.REFUSED, decision__in=waiting)


def open_event(actor, payment, title, aware_on=None, type_name="Refused work"):
    """The event that claims refused work or a late payment, made on first use, with its notice as the next step."""
    if claim_event(payment) is None:
        from tracking.linked_claims import open_claim

        payment.event = open_claim(actor, payment.project, payment.file, title=title, aware_on=aware_on or payment.certified_on, type_name=type_name)
        payment.save(update_fields=["event", "updated_at"])
    return payment.event


@transaction.atomic
def change_statement(actor, payment, amount, sent_on, received_on=None):
    """Correct what was asked for, or when the IPA went out or arrived. Due dates counted from it follow."""
    sent = statement(payment)
    if sent is None:
        raise ValidationError({"detail": "Mark the IPA as sent first."})
    if received_on and received_on < sent_on:
        raise ValidationError({"received_on": "It can't be received before it was sent."})
    before = {"asked": str(payment.asked_amount), "sent_on": str(sent.sent_on), "received_on": str(sent.received_on)}
    payment.asked_amount = None if amount in (None, "") else _amount(amount)
    payment.save(update_fields=["asked_amount", "updated_at"])
    sent.sent_on, sent.received_on = sent_on, received_on
    sent.save(update_fields=["sent_on", "received_on", "updated_at"])
    after = {"asked": str(payment.asked_amount), "sent_on": str(sent_on), "received_on": str(received_on)}
    record_audit(actor, "payment.statement_changed", payment, before=before, after=after)
    return payment


@transaction.atomic
def remove_ipc(actor, payment):
    """An IPC recorded by mistake, or on the wrong month. The payment goes back to waiting for it."""
    if payment.receipts.exists():
        raise ValidationError({"detail": "Remove the money received first, as it was paid against this IPC."})
    was = str(payment.certified_amount)
    payment.certified_on = payment.certified_amount = None
    payment.save(update_fields=["certified_on", "certified_amount", "updated_at"])
    payment.lines.all().delete()
    Milestone.objects.filter(payment=payment, kind="certified", undone_at__isnull=True).update(undone_at=timezone.now())
    record_audit(actor, "payment.ipc_removed", payment, amount=was)
    return payment


@transaction.atomic
def change_receipt(actor, receipt, received_on, amount):
    before = {"amount": str(receipt.amount), "received_on": str(receipt.received_on)}
    receipt.amount, receipt.received_on = _amount(amount), received_on
    receipt.save(update_fields=["amount", "received_on", "updated_at"])
    record_audit(actor, "payment.receipt_changed", receipt.payment, before=before, after={"amount": str(receipt.amount), "received_on": str(received_on)})
    _reopen_if_short(actor, receipt.payment)


@transaction.atomic
def remove_receipt(actor, receipt):
    payment = receipt.payment
    record_audit(actor, "payment.receipt_removed", payment, amount=str(receipt.amount), received_on=str(receipt.received_on))
    receipt.delete()
    _reopen_if_short(actor, payment)


@transaction.atomic
def reopen(actor, payment):
    """Closed too soon. Everything recorded stays."""
    payment.closed_by = payment.closed_on = None
    payment.save(update_fields=["closed_by", "closed_on", "updated_at"])
    Milestone.objects.filter(payment=payment, kind="paid", undone_at__isnull=True).update(undone_at=timezone.now())
    record_audit(actor, "payment.reopened", payment)
    return payment


def _reopen_if_short(actor, payment):
    """A payment can't stay closed as paid once a correction shows it wasn't."""
    if payment.closed_on and received(payment) < (owed(payment) or ZERO):
        reopen(actor, payment)


def timeline(payment, user):
    """Everything on the payment this person can see, in the same shape as an event's trail."""
    from records.selectors import build_timeline
    from tracking.trail import extend

    return extend(payment.file, user, build_timeline(payment.file, user))


def matching(item, create=False):
    """Which payment an email is about, and which step it looks like: (payment, step), or None. No AI.

    A reference it shares with a payment's own records, such as "IPC 7", decides first. Then the words in its subject.
    create makes the month's payment for an IPA when it's missing; otherwise only existing payments match.
    """
    email = getattr(item, "email", None)
    if email is None:
        return None
    step = _step(item, email.direction)
    if item.references:
        links = ItemEventLink.objects.filter(
            event__is_payment=True, event__project=item.project, unlinked_at__isnull=True, item__references__overlap=item.references,
        ).filter(link_shared()).exclude(item=item).select_related("event__payment")
        found = {link.event.payment for link in links}
        if len(found) == 1:
            return found.pop(), step
    if step is None:
        return None
    if step == "statement":
        if create:
            return for_month(item.project, item.day), step
        month = month_start(month_start(item.day) - timedelta(days=1))
        payment = Payment.objects.filter(project=item.project, month=month).first()
        return (payment, step) if payment else None
    payment = _by_number(waiting_for(item.project, step), number_in(item.title))
    return (payment, step) if payment else None


def likeliest(item):
    """For an email that is about payment but fits no month for certain: the latest open payment before it, if any."""
    email = getattr(item, "email", None)
    if email is None or _step(item, email.direction) is None:
        return None
    return Payment.objects.filter(project=item.project, closed_on__isnull=True, month__lte=item.day).order_by("-month").first()


def waiting_for(project, step):
    """The payments an IPC or a payment received could be for, earliest first."""
    found = Payment.objects.filter(project=project, closed_on__isnull=True).order_by("month")
    if step == "ipc":
        return list(found.filter(certified_on__isnull=True, sent_records__kind="statement").distinct())
    return list(found.filter(certified_on__isnull=False))


def _by_number(candidates, wanted):
    """The payment with that number, otherwise the earliest one whose own number doesn't say it's another."""
    numbers = [(payment, number(payment)) for payment in candidates]
    return next((p for p, n in numbers if wanted and n == wanted), None) or next((p for p, n in numbers if not (wanted and n)), None)


def number(payment):
    """What people call it: the 7 in "IPC 7", read from its statement or certificate. None when neither says."""
    sent = statement(payment)
    found = number_in(sent.title) if sent else None
    if found is None and sent and sent.item_id:
        found = number_in(sent.item.title)
    if found is None:
        titles = payment.file.item_links.filter(unlinked_at__isnull=True).filter(link_shared()).order_by("linked_at").values_list("item__title", flat=True)
        found = next((n for n in map(number_in, titles) if n), None)
    return found


def why_matched(payment, item, step):
    """One sentence saying why an email is offered for this month, in terms a person can check."""
    month, wanted = f"{payment.month:%B}", number_in(item.title)
    if step == "statement":
        return f"You sent it on {item.occurred_at.day} {item.occurred_at:%B}, so it should cover the work done in {month}."
    if wanted and number(payment) == wanted:
        return f"Its subject says No. {wanted}, the same as the IPA for {month}."
    if step == "ipc":
        return f"{month} is the earliest payment still waiting for its IPC."
    return f"{month} is the earliest certified payment that hasn't been paid in full."


# Words in the subject that mark a payment email.
WORDS = {
    # First, as "Remittance advice: IPC 5" is about money paid against an IPC, not the IPC itself.
    "receipt": ("received", ("remittance", "payment advice", "payment made", "transfer confirmation")),
    "statement": ("sent", ("statement", "interim payment application", "payment application", "ipa")),
    "ipc": ("received", ("interim payment certificate", "payment certificate", "ipc")),
}


def _step(item, direction):
    # The subject only: minutes or a letter can mention an IPC in passing. A method statement is how work will be
    # done, not a request for payment.
    text = item.title.lower().replace("method statement", "")
    for step, (way, words) in WORDS.items():
        if direction == way and any(re.search(rf"\b{re.escape(word)}\b", text) for word in words):
            return step
    return None


def _words(day):
    return day.isoformat() if day else None


def data(payment, full=False):
    current = stage(payment)
    due = due_dates(payment)
    deductions = payment.lines.exclude(kind=PaymentLine.Kind.REFUSED)
    result = {
        "id": str(payment.pk), "month": payment.month, "month_label": f"{payment.month:%B %Y}",
        "number": number(payment), "asked": payment.asked_amount, "certified": payment.certified_amount, "paid": received(payment), "owed": owed(payment),
        "status": status(payment), "stage": current, "overdue": overdue_amount(payment), "refused": refused_amount(payment),
        "due": {key: _words(value) for key, value in due.items()},
        "no_tax_invoice": current == "tax_invoice",
        "event_id": str(payment.event_id) if claim_event(payment) else None, "file_id": str(payment.file_id),
    }
    chased = invoice(payment) or statement(payment)
    # A follow-up answers the email being chased, where Draft response is.
    result["follow_up_item_id"] = str(chased.item_id) if chased and chased.item_id else None
    if full:
        sent, tax_invoice = statement(payment), invoice(payment)
        result.update(
            # When each step happened, for the line across the top.
            dates={"statement": sent.sent_on if sent else None, "statement_received": sent.received_on if sent else None,
                   "certified": payment.certified_on, "invoice": tax_invoice.sent_on if tax_invoice else None, "paid": payment.closed_on},
            invoice={"number": payment.invoice_number, "amount": payment.invoice_amount, "suggested": with_vat(payment)},
            invoice_not_needed=payment.invoice_not_needed, event_title=payment.event.title if claim_event(payment) else None,
            deductions=[{"id": str(l.pk), "kind": l.kind, "label": l.get_kind_display(), "amount": l.amount} for l in deductions],
            refused_lines=[{"id": str(l.pk), "amount": l.amount, "decision": l.decision, "decision_label": l.get_decision_display()}
                           for l in payment.lines.filter(kind=PaymentLine.Kind.REFUSED)],
            receipts=[{"id": str(r.pk), "amount": r.amount, "on": r.received_on} for r in payment.receipts.order_by("received_on")],
            why=explain(payment, RULE_FOR_STAGE[current]) if current in RULE_FOR_STAGE else None,
            closed_on=payment.closed_on,
        )
    return result
