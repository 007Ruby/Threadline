"""The contract date rules every project tracks, and what each period can be counted from.

These are fixed so a suggestion, an edit and a due date all speak about the same rule. The words a contract uses
differ, so each rule carries search words to find its clause, never a default number of days.
"""
from dataclasses import dataclass

# What a period can start from. A rule has a usual starting point, which a manager can change.
STARTS = {
    "aware": "becoming aware",
    "notice_sent": "sending the notice",
    "previous_claim": "the previous interim claim",
    "effects_ended": "the effects ending",
    "claim_received": "the Engineer receiving the claim",
    "rfi_sent": "sending the RFI",
    "month_end": "the end of each month",
    "statement_sent": "sending the statement",
    "statement_received": "the Engineer receiving the statement",
    "ipc_certified": "the IPC being certified",
    "ipc_received": "receiving the IPC",
    "invoice_sent": "sending the tax invoice",
    "instructed": "being told to make the change",
    "price_sent": "sending your price",
    "claim_rejected": "the Engineer rejecting the claim",
    "dispute_raised": "raising the dispute",
    "dispute_decided": "the decision on the dispute",
    "dispute_objected": "objecting to that decision",
}


@dataclass(frozen=True)
class Rule:
    key: str
    label: str  # Says what is due, read as "<label> within N days of <start>".
    short: str  # Used in sentences, such as "notices".
    start: str
    search: str


RULES = [
    Rule("notice", "Notice of claim", "notices", "aware", "notice of claim became aware days"),
    Rule("detailed_claim", "Detailed claim", "detailed claims", "aware", "fully detailed claim days became aware"),
    Rule("interim_claims", "Interim claims", "interim claims", "previous_claim", "interim claims continuing effect monthly intervals"),
    Rule("final_claim", "Final claim", "final claims", "effects_ended", "final claim days after end of effects"),
    Rule("engineer_reply", "Engineer's reply to a claim", "the Engineer's replies to claims", "claim_received", "Engineer respond approval disapproval claim days"),
    Rule("rfi_reply", "Reply to an RFI", "replies to RFIs", "rfi_sent", "Engineer respond request for information instruction days"),
    Rule("monthly_statement", "Monthly statement", "monthly statements", "month_end", "Statement after end of each month"),
    Rule("ipc", "Interim Payment Certificate", "IPCs", "statement_received", "Interim Payment Certificate days after receiving Statement"),
    Rule("tax_invoice", "Tax invoice", "tax invoices", "ipc_certified", "tax invoice VAT payment certificate"),
    Rule("payment", "Payment", "payments", "statement_received", "Employer shall pay amount certified days after Engineer receives Statement"),
    Rule("verbal_confirmation", "Confirming a verbal instruction", "confirmations of verbal instructions", "instructed", "oral instructions confirmed in writing days Engineer"),
    Rule("variation_price", "Price for a variation", "prices for variations", "instructed", "Variation Contractor respond proposal evaluation programme days"),
    Rule("variation_reply", "Engineer's answer on a variation", "the Engineer's answers on variations", "price_sent", "Engineer respond Variation proposal approval disapproval comments"),
    # What a dispute goes through differs from contract to contract (see tracking/dispute_route.py), so most contracts set only some of these.
    Rule("dispute_raise", "Raising a dispute", "disputes", "claim_rejected", "dispute notice referred days after Engineer determination"),
    Rule("dispute_decision", "Decision on a dispute", "decisions on disputes", "dispute_raised", "dispute board adjudicator decision within days"),
    Rule("dispute_objection", "Objecting to a decision on a dispute", "objections to a decision", "dispute_decided", "notice of dissatisfaction days after decision"),
    Rule("dispute_talks", "Talks to settle a dispute", "talks to settle a dispute", "dispute_raised", "settled amicably days before arbitration"),
    Rule("suspension_notice", "Notice before suspending work", "notices before suspending work", "notice_sent", "Contractor suspend work notice days"),
    Rule("termination_notice", "Notice before terminating", "notices before terminating", "notice_sent", "Contractor terminate Contract notice days"),
]

BY_KEY = {rule.key: rule for rule in RULES}


def sentence(rule_key, period_days, day_basis, start):
    """One plain sentence, as the small confirm box asks it."""
    rule = BY_KEY[rule_key]
    days = "working days" if day_basis == "working" else "days"
    return f"Your contract says {rule.short} are due within {period_days} {days} of {STARTS.get(start, start)}."
