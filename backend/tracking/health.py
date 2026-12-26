"""Payment health: how early or late each month was certified and paid, and the average across the project.

Everything is counted from recorded dates and the contract's own deadlines, with no AI. Where the contract gives no
deadline nothing is called late: it says how long the step took instead.
"""
from django.utils import timezone

from tracking import payments

# Steps that can be held against a deadline. One still waiting counts from the day it became late, or the worst delay
# would be missing from the average until it ended.
JUDGED = ("early", "on_time", "late", "still_late")


def paid_on(payment):
    """The day the last of what's owed arrived, or None while any is still to come."""
    owed, total = payments.owed(payment), payments.ZERO
    if owed is None:
        return None
    for receipt in payment.receipts.order_by("received_on"):
        total += receipt.amount
        if total >= owed:
            return receipt.received_on
    return payment.closed_on


def _step(start, due, done, today):
    """One step: {"state", "days", "due", "on"}. days is late when positive, early when negative, or how long it took."""
    found = {"due": due, "on": done}
    if start is None:
        return {**found, "state": "not_started", "days": None}
    if due is None:
        return {**found, "state": "took" if done else "waiting", "days": ((done or today) - start).days}
    days = ((done or today) - due).days
    if done is None:
        return {**found, "state": "still_late" if days > 0 else "waiting", "days": days}
    return {**found, "state": "late" if days > 0 else "early" if days < 0 else "on_time", "days": days}


def of_payment(payment, today=None):
    """The Engineer's certificate, then the Employer's money. The money can't be judged until there's a certificate."""
    today = today or timezone.localdate()
    due, sent = payments.due_dates(payment), payments.statement(payment)
    received = (sent.received_on or sent.sent_on) if sent else None
    return {
        "certification": _step(received or payment.certified_on, due["ipc"], payment.certified_on, today),
        "payment": _step(payment.certified_on, due["payment"], paid_on(payment), today),
    }


def _average(steps):
    """The average against the deadline, or how long it takes where the contract sets none. None with nothing to count."""
    judged = [step for step in steps if step["state"] in JUDGED]
    taken = [step for step in steps if step["state"] == "took"]
    counted = judged or taken
    if not counted:
        return None
    return {
        "against": "deadline" if judged else "none", "days": round(sum(step["days"] for step in counted) / len(counted)),
        "count": len(counted), "still_waiting": sum(step["state"] == "still_late" for step in counted),
    }


def averages(months):
    """Across the project, from each payment's own health."""
    return {key: _average([month[key] for month in months]) for key in ("certification", "payment")}
