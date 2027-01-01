"""Invented records for the demo project, kept apart from the code that loads them.

Dates are days before the day the seed runs, so the brief and calendar always have recent activity.
Names and email addresses are fictional. The contract is the SAMA/BuildCo sample contract.
"""
USERNAME = "demo"
PASSWORD = "ReemGardens2026"

COMPANY = "BuildCo Contracting LLC (demo)"
MAILBOX_ADDRESS = "commercial@buildco.example"
PROJECT = {
    "name": "Reem Gardens — Package 2",
    "employer_name": "SAMA Real Estate Development LLC",
    "contractor_name": "BuildCo Contracting LLC",
    "engineer_name": "AECOM Middle East Ltd.",
}

# The order in Clause 2 of the Contract Agreement. Managers can change it on the Contract page.
PART_PRIORITY = [
    "Contract Agreement",
    "Part II — Particular Conditions of Contract",
    "Appendix A — Contract Data",
    "Part I — General Conditions of Contract",
    "Appendix B — Schedule of Key Dates and Contract Documents",
    "Appendix C — Forms of Security (Specimen)",
    "Signature Page",
]

SAMA = "Khalid Rahman <k.rahman@sama.example>"
ENGINEER = "Omar Haddad, Engineer's Representative <o.haddad@engineer.example>"
BUILDCO = "Commercial team <commercial@buildco.example>"
SITE = "Site team <site@buildco.example>"

EVENTS = [
    {
        "key": "access",
        "title": "Late access to Zone C", "type": "access_delay",
        "description": "SAMA's sales pavilion occupied the Building C footprint until handover, six weeks late. Piling for Building C was delayed.",
        "days_ago": 165,
    },
    {
        "key": "drawings",
        "title": "Late basement MEP drawings", "type": "information_delay",
        "description": "Coordinated basement MEP drawings were issued late, holding up the basement slab pour.",
        "days_ago": 64,
    },
    {
        "key": "facade",
        "title": "Façade cladding change (EI-031)", "type": "variation",
        "description": "The Engineer instructed ceramic rainscreen panels instead of aluminium composite panels on levels 3 to 8.",
        "days_ago": 21,
    },
]

# One month's payment, not an event. Its emails below name it as their "event" and are filed under the payment.
PAYMENTS = [
    {"key": "ipc5", "statement_days_ago": 75, "statement": "statement-5", "received_days_ago": 68, "asked": "5400000",
     "certified": "4860000", "certified_days_ago": 47, "lines": [{"kind": "retention", "amount": "540000"}],
     "invoice": {"number": "TI-0105", "amount": "5103000", "days_ago": 45}},
]

EMAILS = [
    {
        "key": "pavilion", "days_ago": 165, "direction": "received", "from": SAMA, "to": [BUILDCO], "event": "access",
        "subject": "Zone C handover: sales pavilion relocation",
        "body": "Dear BuildCo,\n\nThe relocation of the sales pavilion from the Building C footprint has been delayed by the marketing team. We now expect to hand over Zone C in mid-July. Please re-sequence your works accordingly.\n\nRegards,\nKhalid Rahman\nSAMA Real Estate Development",
    },
    {
        "key": "access-notice", "days_ago": 158, "direction": "sent", "from": BUILDCO, "to": [ENGINEER], "event": "access",
        "subject": "Notice of claim: delayed access to Zone C (Sub-Clause 20.1)",
        "body": "Dear Sir,\n\nWe give notice under Sub-Clause 20.1 that we consider ourselves entitled to an extension of time and Cost plus profit under Sub-Clause 2.1, arising from the Employer's failure to give access to Zone C. We will keep contemporary records and submit full particulars.\n\nYours faithfully,\nBuildCo Contracting LLC",
    },
    {
        "key": "access-ack", "days_ago": 150, "direction": "received", "from": ENGINEER, "to": [BUILDCO], "event": "access",
        "responds_to": "access-notice",
        "subject": "RE: Notice of claim: delayed access to Zone C (Sub-Clause 20.1)",
        "body": "Dear BuildCo,\n\nWe acknowledge receipt of your notice. Please submit your fully detailed claim, including a time impact analysis and records of resources on standby, within the period stated in Sub-Clause 20.1.\n\nRegards,\nOmar Haddad",
    },
    {
        "key": "rfi-023", "days_ago": 64, "direction": "sent", "from": BUILDCO, "to": [ENGINEER], "event": "drawings",
        "subject": "RFI-023: basement MEP coordination drawings outstanding",
        "body": "Dear Omar,\n\nThe coordinated basement MEP drawings (M-210 to M-240) are still outstanding. We need them by the end of next week to keep the basement slab pour on programme. Please confirm the issue date.\n\nRegards,\nBuildCo Contracting LLC",
    },
    {
        "key": "rfi-023-reply", "days_ago": 57, "direction": "received", "from": ENGINEER, "to": [BUILDCO], "event": "drawings",
        "responds_to": "rfi-023",
        "subject": "RE: RFI-023: basement MEP coordination drawings outstanding",
        "body": "Dear BuildCo,\n\nThe MEP consultant is resolving clashes with the structural drawings. We expect to issue the coordinated set in about three weeks.\n\nRegards,\nOmar Haddad",
    },
    {
        "key": "slab-hold", "days_ago": 35, "direction": "received", "from": SITE, "to": [BUILDCO], "event": "drawings",
        "subject": "Basement slab pour on hold",
        "body": "The basement slab pour for grids B4 to B9 is on hold until we receive the MEP sleeves layout. The pour crew and pump are on standby. Daily standby records are attached to the site diary.",
    },
    {
        "key": "ei-031", "days_ago": 21, "direction": "received", "from": ENGINEER, "to": [BUILDCO], "event": "facade",
        "subject": "Engineer's Instruction EI-031: façade cladding",
        "body": "Dear BuildCo,\n\nYou are instructed to replace the aluminium composite panels on levels 3 to 8 of Buildings A and B with ceramic rainscreen panels to the attached specification. Proceed with the change.\n\nRegards,\nOmar Haddad",
    },
    {
        "key": "panel-lead-time", "days_ago": 12, "direction": "received", "from": "Gulf Facades <sales@facades.example>", "to": [BUILDCO], "event": "facade",
        "subject": "Ceramic rainscreen panels: lead time",
        "body": "Thank you for your enquiry. The lead time for the specified ceramic rainscreen panels is 14 weeks from approval of shop drawings. Pricing is attached.",
    },
    {
        "key": "statement-5", "days_ago": 75, "direction": "sent", "from": BUILDCO, "to": [ENGINEER], "event": "ipc5",
        "subject": "Statement 5: interim payment application (Sub-Clause 14.3)",
        "body": "Dear Omar,\n\nPlease find attached Statement 5 with supporting documents for work completed to the end of the month.\n\nRegards,\nBuildCo Contracting LLC",
    },
    {
        "key": "statement-5-ack", "days_ago": 68, "direction": "received", "from": ENGINEER, "to": [BUILDCO], "event": "ipc5",
        "responds_to": "statement-5",
        "subject": "RE: Statement 5: interim payment application (Sub-Clause 14.3)",
        "body": "Dear BuildCo,\n\nWe confirm receipt of Statement 5 and the supporting documents, which are complete. We will issue the Interim Payment Certificate in due course.\n\nRegards,\nOmar Haddad",
    },
    {
        "key": "ipc5-chase", "days_ago": 6, "direction": "sent", "from": BUILDCO, "to": [SAMA, ENGINEER], "event": "ipc5",
        "subject": "IPC 5 overdue: financing charges (Sub-Clause 14.8)",
        "body": "Dear Khalid,\n\nThe amount certified in IPC 5 has not been received within the period in Sub-Clause 14.7. We reserve our right to financing charges under Sub-Clause 14.8 and ask that payment is made immediately.\n\nRegards,\nBuildCo Contracting LLC",
    },
    {
        "key": "crane", "days_ago": 1, "direction": "received", "from": SITE, "to": [BUILDCO],
        "subject": "Tower crane TC-2 out of service",
        "body": "TC-2 failed its weekly inspection this morning (slew brake). The supplier's engineer can attend in four days. Level 9 formwork on Building B is on hold.",
    },
    {
        "key": "night-works", "days_ago": 0, "direction": "received", "from": ENGINEER, "to": [BUILDCO],
        "subject": "Night works: Building A level 10 slab",
        "body": "Dear BuildCo,\n\nWe note your intention to pour the Building A level 10 slab overnight. Please submit a request for prior written approval, with the noise mitigation plan, before any night work.\n\nRegards,\nOmar Haddad",
    },
    {
        "key": "newsletter", "days_ago": 2, "direction": "received", "from": "Building Supplies Monthly <news@supplies.example>", "to": [BUILDCO],
        "not_relevant": True,
        "subject": "December offers on site equipment",
        "body": "This month's offers on scaffolding, site lighting and safety equipment.",
    },
]

ACTIONS = [
    {"event": "access", "days_ago": 120, "title": "Zone C handed over", "body": "Zone C handed over to BuildCo, as recorded in the joint site inspection."},
    {"event": "access", "days_ago": 115, "title": "Detailed claim submitted", "body": "Fully detailed claim for a 38-day extension of time and Cost plus profit, reference BC-CL-004."},
    {"event": "drawings", "days_ago": 40, "title": "Notice sent under Sub-Clause 1.9", "body": "Notice of delay caused by late drawings, reference BC-L-0211."},
    {"event": "facade", "days_ago": 18, "title": "Instruction acknowledged", "body": "EI-031 acknowledged, with all rights reserved on time and cost."},
]

# Each due date names the record that starts it and the exact contract words that set its period.
# "from_ai" ones are created as AI suggestions and then confirmed, to show both kinds of source.
NOTICE_28 = "not later than 28 days after it became aware, or should have become aware, of the event or circumstance"
DETAILED_42 = "submit a fully detailed claim within 42 days"
PAYMENT_56 = "within 56 (fifty-six) days after the Engineer receives the Statement and supporting documents"
PART_I = "Part I — General Conditions of Contract"

DEADLINES = [
    {"event": "access", "action": "Submit fully detailed claim", "start_days_ago": 158, "period_days": 42, "status": "done",
     "start": "access-notice", "clause": (PART_I, "20.1"), "quote": DETAILED_42},
    {"event": "drawings", "action": "Submit fully detailed claim", "start_days_ago": 40, "period_days": 42, "status": "open",
     "start": "Notice sent under Sub-Clause 1.9", "clause": (PART_I, "20.1"), "quote": DETAILED_42},
    {"event": "facade", "action": "Give notice of claim (Sub-Clause 20.1)", "start_days_ago": 21, "period_days": 28, "status": "open",
     "start": "ei-031", "clause": (PART_I, "20.1"), "quote": NOTICE_28, "from_ai": True,
     "reason": "EI-031 changes the facade, which may entitle BuildCo to time and money, so the notice period started."},
]

# Waiting for a person to confirm, so the suggestion cards can be tried without an OpenAI key.
SUGGESTED_DUE_DATES = [
    {"event": "drawings", "action": "Give notice of claim (Sub-Clause 20.1)", "start": "slab-hold", "period_days": 28,
     "clause": (PART_I, "20.1"), "quote": NOTICE_28,
     "reason": "The slab pour was put on hold for the missing drawings, which is when BuildCo became aware of the delay."},
]

NOTES = [
    {"note_type": "preference", "text": "Sign letters as: Contracts Manager, BuildCo Contracting LLC. Keep a formal tone."},
    {"note_type": "contract_statement", "text": "Notices go to the Engineer by email and by hand to the AECOM site office."},
]
