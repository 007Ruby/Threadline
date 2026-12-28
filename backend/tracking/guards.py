"""Things that look wrong, noticed before they're recorded. None of them blocks: a person can always carry on.

Each check returns a Question to put to them, or None. core/confirm.py asks it, and keeps that they carried on.
"""
import re
from datetime import timedelta
from email.utils import parseaddr

from django.db.models import Min
from django.utils import timezone

from accounts.domains import company_addresses, company_domains, domain_of
from core.confirm import Question
from core.figures import missing
from records.attachments import item_text
from records.models import EmailDetail, Item

FAR_BEFORE = timedelta(days=60)


def _day(value):
    return f"{value.day} {value:%B %Y}"


def _money(project, amount):
    return f"{project.currency} {amount:,.2f}".removesuffix(".00")


# Dates -------------------------------------------------------------------------------------------------------------

def dates(project, what, on, after=None, after_what=""):
    """A day still to come, long before the project's first record, or before what it follows."""
    if on is None:
        return []
    asked = []
    if on > timezone.localdate():
        asked.append(Question(f"future-{on}", f"{_day(on)} hasn't happened yet. Is that when {what}?"))
    first = Item.objects.filter(project=project).aggregate(first=Min("occurred_at"))["first"]
    if first and on < timezone.localtime(first).date() - FAR_BEFORE:
        asked.append(Question(f"early-{on}", f"{_day(on)} is long before anything else on this project. Is that when {what}?"))
    if after and on < after:
        asked.append(Question(f"before-{on}-{after}", f"{_day(on)} is before {after_what} on {_day(after)}. Is that right?"))
    return asked


# Money -------------------------------------------------------------------------------------------------------------

def more_than(project, amount, limit, words):
    """More than it should be at most, such as more certified than was asked for."""
    if amount is None or limit is None or amount <= limit:
        return None
    return Question(f"more-{amount}-{limit}", f"{_money(project, amount)} is more than the {_money(project, limit)} {words}. Is that right?")


def far_from(project, amount, other, words):
    """Over three times more or less than the figure it answers: often a misplaced digit."""
    if not amount or not other or other / 3 <= amount <= other * 3:
        return None
    return Question(f"far-{amount}-{other}", f"{_money(project, amount)} is very different from the {_money(project, other)} {words}. Is that right?")


def in_email(project, item, amount, more=()):
    """A figure someone is saving from an email that the email doesn't give."""
    given = [f"AED {value:,.2f}" for value in (amount, *more) if value]
    if item is None or not given:
        return None
    absent = missing(", ".join(given), f"{item.title}\n{item_text(item)}")
    if not absent:
        return None
    figures = " and ".join(words.replace("AED", project.currency).removesuffix(".00") for words in absent)
    return Question(f"not-in-{item.pk}-{figures}", f"“{item.title}” doesn't say {figures}. Is that what it means?")


# The same thing twice -----------------------------------------------------------------------------------------------

def same_receipt(payment, on, amount):
    from tracking.models import PaymentReceipt

    other = PaymentReceipt.objects.filter(project=payment.project, received_on=on, amount=amount).select_related("payment").first()
    return other and Question(f"receipt-{other.pk}", f"{_money(payment.project, amount)} received on {_day(on)} is already recorded for {other.payment.month:%B %Y}. Is this another one?")


def same_ipc(payment, on, amount):
    from tracking.models import Payment

    other = Payment.objects.filter(project=payment.project, certified_on=on, certified_amount=amount).exclude(pk=payment.pk).first()
    return other and Question(f"ipc-{other.pk}", f"An IPC for {_money(payment.project, amount)} on {_day(on)} is already recorded for {other.month:%B %Y}. Is this another one?")


def already_agreed(issue, amount):
    """A claim's money that a variation on the same event already gives."""
    from tracking import variations

    variation = variations.of(issue.event)
    if variation is None or not amount or variation.agreed_amount != amount:
        return None
    return Question(f"agreed-{variation.pk}", f"{_money(issue.project, amount)} is already agreed for this variation. Is this extra money on top of it?")


# Who and what an email is -------------------------------------------------------------------------------------------

def sender(item):
    """An answer from your own company, or from someone who has never written on this project."""
    email = getattr(item, "email", None)
    if email is None or email.direction != EmailDetail.Direction.RECEIVED:
        return None
    address = parseaddr((email.from_to_cc or {}).get("from", ""))[1].lower()
    if not address:
        return None
    company = item.project.company
    if domain_of(address) in company_domains(company) or address in company_addresses(company):
        return Question(f"own-{item.pk}", f"This email is from {address}, at your own company, so it may not be their answer.")
    others = EmailDetail.objects.filter(item__project=item.project).exclude(item=item)
    known = others.filter(from_to_cc__from__icontains=f"@{domain_of(address)}").exists() or any(
        f"@{domain_of(address)}" in " ".join(people.get("to") or []).lower() for people in others.filter(direction="sent").values_list("from_to_cc", flat=True) if people)
    return None if known or not others.exists() else Question(f"new-{item.pk}", f"This email is from {address}. Nobody there has written on this project before.")


TERMS = (r"(?:(?:sub-?)?clause\s+\d[\d.]*|payment terms?|terms of payment|notice period|defects (?:notification|liability) period|delay damages|liquidated damages|"
         r"retention|performance (?:bond|security)|conditions of contract|time for payment)")
CHANGES = r"(?:amend(?:ed|s|ing)?|replac(?:e|ed|es|ing)|revis(?:e|ed|es|ing)|chang(?:e|ed|es|ing)|extend(?:ed|s|ing)?|reduc(?:e|ed|es|ing)|delet(?:e|ed|es)|waiv(?:e|ed|es))"
# "Change the stone under Clause 13" orders work. "Amend Clause 13" changes the contract.
NEW_TERMS = re.compile(rf"\b{TERMS}\b[^.;\n]{{0,60}}\b{CHANGES}\b|\b{CHANGES}\b(?:(?!\b(?:under|per|to|by|in accordance)\b)[^.;\n]){{0,60}}\b{TERMS}\b", re.I)


def new_terms(item):
    """An order or a letter that seems to change the contract itself, which only a signed amendment can do."""
    found = NEW_TERMS.search(" ".join(item_text(item).split()))
    return found and Question(f"terms-{item.pk}", f"It also says “{found.group(0)}”. An order changes the work, not the contract's terms. Those only change with an amendment both sides sign.")


# Dates still running ------------------------------------------------------------------------------------------------

def running(event):
    """Contract dates still open on the event, which closing it or saying "no notice needed" would leave behind."""
    from records.models import Deadline
    from tracking.contract_dates import count
    from tracking.models import Issue

    open_dates = [(d.action, d.due_date) for d in Deadline.objects.filter(event=event, status=Deadline.Status.OPEN).exclude(due_date=None).order_by("due_date")]
    if event.aware_on and not event.issues.filter(kind=Issue.Kind.NOTICE).exists():  # Once a notice is started, its date is one of the above.
        found = count(event.project, "notice", {"aware": event.aware_on}, "aware")
        if found:
            open_dates.append(("Give notice of a claim", found["due"]))
    return [(action, due) for action, due in open_dates if due >= timezone.localdate()]


def left_running(event, doing):
    found = running(event)
    if not found:
        return None
    listed = "; ".join(f"{action.rstrip('.')} by {_day(due)}" for action, due in found[:3])
    return Question(f"running-{event.pk}-{doing}", f"This still has a contract date running: {listed}. If it passes, you could lose the right to claim. Why isn't it needed?", reason=True)
