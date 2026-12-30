"""One payment at each step, a month apart, newest first."""
from datetime import timedelta

from core.practice_drafts import draft
from tracking import issues, payments, sending
from tracking.models import Issue


def seed(user, project, ago):
    """Returns the paid month and one with its IPC, so a finished variation and a half-built one can point to their IPAs."""
    months, month = [], payments.month_start(ago(0))
    for _ in range(10):
        month = payments.month_start(month - timedelta(days=1))
        months.append(payments.start_month(user, project, month))
    current = payments.start_month(user, project, ago(0))
    last, two, three, four, five, six, seven, eight, nine, ten = months
    assert payments.stage(current) == payments.stage(last) == "statement_due"  # Last month's IPA is ready to send.

    def sent(payment, asked):
        payments.record_statement(user, payment, payments.month_end(payment.month) + timedelta(days=5), asked)

    def certified(payment, asked, amount, *lines, invoice=None):
        sent(payment, asked)
        on = payments.statement(payment).sent_on + timedelta(days=24)
        payments.record_ipc(user, payment, min(on, ago(1)), amount, [{"kind": kind, "amount": value} for kind, value in lines])
        if invoice:
            payments.record_invoice(user, payment, min(on + timedelta(days=1), ago(0)), number=invoice[0], amount=invoice[1])

    # Refused work you chose to ask for again, which last month's IPA reminds you about.
    certified(two, "1200000", "1100000", ("retention", "60000"), ("refused", "40000"))
    payments.decide_refused(user, two.lines.get(kind="refused"), "ask_later")
    # Waiting for the IPC, with a reminder that comes up today.
    sent(three, "1150000")
    sending.remind(user, payments.statement(three), ago(0))
    # Certified short, and nobody has said why.
    certified(four, "1000000", "900000", invoice=("SC-07", "945000"))
    # All the money is in, with no tax invoice needed, so it asks whether it's fully paid.
    certified(five, "980000", "930000", ("retention", "50000"))
    payments.need_invoice(user, five, False)
    payments.record_receipt(user, five, ago(9), "930000")
    # Refused work claimed in its own event, and refused work accepted, with part of the money in.
    certified(six, "1050000", "940000", ("refused", "80000"), ("refused", "30000"), invoice=("SC-05", "987000"))
    payments.record_receipt(user, six, ago(20), "500000")
    payments.decide_refused(user, six.lines.get(amount=80000), "event")
    payments.decide_refused(user, six.lines.get(amount=30000), "accepted")

    # Never paid: a notice of suspension whose time is up, one still running, and a notice of termination being written.
    certified(seven, "900000", "855000", ("retention", "45000"), invoice=("SC-04", "897750"))
    sending.mark_sent(user, project, kind="suspension", title="Notice of suspension", sent_on=ago(30), received_on=ago(29), event=seven.file)
    certified(eight, "870000", "830000", ("retention", "40000"), invoice=("SC-03", "871500"))
    sending.mark_sent(user, project, kind="suspension", title="Notice of suspension", sent_on=ago(5), received_on=ago(4), event=eight.file)
    certified(nine, "840000", "800000", ("retention", "40000"), invoice=("SC-02", "840000"))
    issues.start(user, nine.file, Issue.Kind.TERMINATION)
    draft(user, nine.file, "termination", "Notice of termination", "We give notice under Clause 16.2 that we may end the Contract, as this payment remains late.")

    # Paid and closed, after a notice of suspension that worked.
    certified(ten, "820000", "780000", ("retention", "40000"), invoice=("SC-01", "819000"))
    payments.record_receipt(user, ten, payments.statement(ten).sent_on + timedelta(days=50), "819000")
    late = sending.mark_sent(user, project, kind="suspension", title="Notice of suspension", sent_on=payments.statement(ten).sent_on + timedelta(days=30), event=ten.file)
    issues.fixed(user, Issue.objects.get(warning=late))
    payments.close(user, ten)
    return ten, two
