"""A second practice project that shows every step Threadline has, one record for each.

The first practice project tells the story of one job, so it can't hold every step: its contract sets no last day to
challenge a rejected claim, for one. This one has its own short contract, which does. It's written for practice, names nobody real and
isn't copied from a standard form. seed_practice adds it only when asked, because someone in two projects is asked
which one each new email belongs to.
"""
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from contracts.models import ContractPart
from contracts.search import current_chunks
from contracts.services import ingest_contract, upload
from core import practice_clinic_claims, practice_clinic_payments, practice_clinic_variations, practice_paths, practice_workflows
from core.simple_pdf import simple_pdf
from projects.models import MailboxConnection, ProjectMembership
from projects.services import create_project
from records.quotes import quote_in
from tracking.models import ContractDate, ContractReading
from tracking.prefill import likely
from tracking.rules import BY_KEY

PROJECT = {
    "name": "Safa Clinic — every step (practice)", "employer_name": "Safa Health LLC", "contractor_name": "BuildCo Contracting LLC",
    "engineer_name": "Dune Engineering Consultants",
}

CONTRACT = """PART I
CONDITIONS FOR PRACTICE
1.9 Questions. The Engineer shall answer questions as soon as practicable.
3.3 Instructions. An instruction given verbally shall be confirmed by the Contractor
in writing within 3 days of being given.
8.2 Time for Completion. The Contractor shall reach the Completion Date of 30 June 2028.
13.3 Price for a Variation. The Contractor shall send its price and time for a Variation
within 14 days of the instruction.
13.4 Answer on a Variation. The Engineer shall answer the price for a Variation
within 21 days of receiving it.
14.1 Price. The Contract Price is AED 42,000,000, excluding VAT.
14.3 Monthly Statement. The Contractor shall send a Statement within 7 days of the end of each month.
14.5 Tax Invoices. The Contractor shall send its tax invoice within 5 days of a payment certificate.
14.6 Payment Certificate. The Engineer shall certify within 28 days of receiving a Statement.
14.7 Payment. The Employer shall pay within 56 days of the Engineer receiving the Statement.
14.8 Delayed Payment. The Contractor shall be entitled to receive interest at 5% a year on any overdue amount.
16.1 Suspension. If payment is late, the Contractor may suspend the work after giving 21 days of notice.
16.2 Termination. If payment remains late, the Contractor may end the Contract after giving 14 days of notice.
20.1 Claims. The Contractor shall give notice of a claim within 28 days of becoming aware of its cause,
and send the full claim within 42 days of becoming aware of it. While the effects continue,
an update shall follow every 30 days, and the last claim within 28 days of the effects ending.
20.2 Reply to a Claim. The Engineer shall reply to a claim within 42 days of receiving it.
20.3 Disputes. If the Engineer rejects a claim, the Contractor may refer the dispute to the Dispute Board
within 28 days of the rejection.
"""

# (rule, days or None, counted from, the contract's words, how it stands). "check" waits for someone to accept it.
DATES = [
    ("notice", 28, "aware", "give notice of a claim within 28 days of becoming aware", "accepted"),
    ("detailed_claim", 42, "aware", "send the full claim within 42 days of becoming aware", "accepted"),
    ("interim_claims", 30, "previous_claim", "an update shall follow every 30 days", "check"),
    ("final_claim", 28, "effects_ended", "the last claim within 28 days of the effects ending", "accepted"),
    ("engineer_reply", 42, "claim_received", "reply to a claim within 42 days of receiving it", "accepted"),
    ("rfi_reply", None, "rfi_sent", "answer questions as soon as practicable", "target"),
    ("monthly_statement", 7, "month_end", "send a Statement within 7 days of the end of each month", "accepted"),
    ("ipc", 28, "statement_received", "certify within 28 days of receiving a Statement", "accepted"),
    ("tax_invoice", None, "ipc_certified", "", "asked"),
    ("payment", 56, "statement_received", "pay within 56 days of the Engineer receiving the Statement", "accepted"),
    ("verbal_confirmation", 3, "instructed", "in writing within 3 days of being given", "accepted"),
    ("variation_price", 14, "instructed", "within 14 days of the instruction", "differs"),
    ("variation_reply", 21, "price_sent", "within 21 days of receiving it", "accepted"),
    ("dispute_raise", 28, "claim_rejected", "within 28 days of the rejection", "accepted"),
    ("suspension_notice", 21, "notice_sent", "suspend the work after giving 21 days of notice", "accepted"),
    ("termination_notice", 14, "notice_sent", "end the Contract after giving 14 days of notice", "accepted"),
]
CLAUSES = {"variation_reply": "13.4", "variation_price": "13.3"}  # Their words alone fit more than one clause.
TYPED_DAYS, TARGET_DAYS = 21, 10


def _where(project, quote, clause=""):
    chunks = current_chunks(project)
    return next(c for c in (chunks.filter(clause_refs__contains=[clause]) if clause else chunks) if quote_in(c.text, quote))


def _contract_dates(user, noor, project):
    now = timezone.now()
    for rule, days, start, quote, standing in DATES:
        chunk = _where(project, quote, CLAUSES.get(rule, "")) if quote else None
        label = f"{chunk.part.name}, {chunk.heading}" if chunk else ""
        state = "period" if days else "no_fixed_period" if quote else "not_found"
        date = ContractDate(project=project, rule=rule)
        read = {"state": state, "period_days": days, "day_basis": "calendar", "counted_from": start, "quote": quote, "label": label,
                "chunk_id": str(chunk.pk) if chunk else None, "reason": "Read from the contract." if quote else ""}
        if standing in ("check", "asked"):
            date.suggested = read
        else:
            date.state, date.period_days, date.counted_from = state, days, start
            date.source_chunk, date.source_label, date.source_quote = chunk, label, quote
            date.confirmed_by, date.confirmed_at = user, now
        if standing == "asked":
            date.asked_by, date.asked_at = noor, now
            # The AI missed this one, so the row points at the clause that looks close, for a person to pick.
            date.suggested = {**read, "check": {"why": "The AI didn't find this, but these clauses look close.", "clauses": likely(project, BY_KEY[rule])}}
        if standing == "target":
            date.period_days = TARGET_DAYS  # Your own number, where the contract gives none.
        if standing == "differs":  # Typed by hand, and the contract says something else.
            date.period_days, date.entered_by_hand, date.suggested, date.source_quote, date.source_label, date.source_chunk = TYPED_DAYS, True, read, "", "", None
        date.save()
    # Filled in here, so it isn't also waiting to be read.
    ContractReading.objects.update_or_create(project=project, defaults={"state": ContractReading.State.DONE, "started_at": now, "rules": list(BY_KEY)})


def seed(user, noor):
    """Add the project with everything in it. Every step goes through the same code as the app, dated back from today."""
    project = create_project(user, **PROJECT)
    ProjectMembership.objects.create(project=project, user=noor, role=ProjectMembership.Role.MEMBER)
    # Not a real inbox: new emails keep arriving through the first practice project.
    mailbox = MailboxConnection.objects.create(project=project, user=user, address="clinic@buildco.example", connected_at=timezone.now(),
                                               status=MailboxConnection.Status.DISCONNECTED)
    ingest_contract(user, project, simple_pdf([CONTRACT.splitlines()]), "Safa Clinic practice contract")
    # A newer copy someone uploaded and hasn't checked, with a different notice period and a blank page.
    revised = CONTRACT.replace("notice of a claim within 28 days", "notice of a claim within 21 days").splitlines()
    upload(user, project, SimpleUploadedFile("Safa Clinic contract, revision B.pdf", simple_pdf([revised, []])))
    ContractPart.objects.filter(project=project).update(precedence_rank=1, rank_confirmed_by=user)
    _contract_dates(user, noor, project)
    today = timezone.localdate()
    ago = lambda days: today - timedelta(days=days)  # noqa: E731
    paid, part = practice_clinic_payments.seed(user, project, ago)
    practice_clinic_variations.seed(user, project, ago, paid, part, mailbox)
    practice_clinic_claims.seed(user, project, ago)
    practice_paths.seed_every_step(user, project, mailbox)
    practice_workflows.seed(user, project, mailbox)
    return project
