"""A practice scenario for trying Threadline with your own Gmail and a colleague. See seed_practice.

It starts part-way through a project, so there is history for the AI to work with. Two people share the project:
you (the contracts manager) and Noor Khalil (the quantity surveyor). Each history email belongs to one of them
("owner"), two are kept private to their owner, and one is left unfiled, so the privacy and drafting rules can be tried. The practice seed guide
describes every record and what each person sees. Names are fictional.
"""
from core.demo_data import PART_PRIORITY  # noqa: F401

PROJECT = {
    "name": "Reem Gardens — Package 3 (practice)",
    "employer_name": "SAMA Real Estate Development LLC",
    "contractor_name": "BuildCo Contracting LLC",
    "engineer_name": "AECOM Middle East Ltd.",
}

ENGINEER = "Layla Nasser, Engineer's Representative <l.nasser@engineer.example>"
SITE = "Site team <site@buildco.example>"
YOU = "Contracts manager <{you}>"
# "{you}" is always the owner's own address, so Noor's sent emails come from hers.
NOOR = "Noor Khalil, Quantity Surveyor <{you}>"
LAWYER = "Maya Hadi, Hadi & Partners <m.hadi@hadilaw.example>"

# The practice company's own domain, so its site team and Noor count as internal in drafts.
COMPANY_DOMAIN = "buildco.example"

# The colleague the seed adds to the project. Development only: seed_practice refuses to run without DEBUG.
COLLEAGUE = {"username": "noor", "password": "Practice-Noor-2026", "display_name": "Noor Khalil", "address": "noor@buildco.example"}

EVENTS = [
    {
        "key": "groundwater",
        "title": "Unforeseen groundwater at Building D", "type": "site_conditions",
        "description": (
            "Excavation for the Building D basement struck groundwater at -4.2 m, about 2.5 m higher than the "
            "Employer's geotechnical report shows. Dewatering was needed before work could continue."
        ),
        "days_ago": 20,
    },
    {
        "key": "ei044",
        "title": "Podium waterproofing change (EI-044)", "type": "variation",
        "description": "The Engineer instructed a PVC membrane in place of the bituminous membrane on the podium deck.",
        "days_ago": 12,
    },
    {
        "key": "crane",
        "title": "Tower crane TC-1 breakdown", "type": "other", "type_name": "Our own plant",
        "description": "TC-1's slewing gearbox failed. BuildCo's own crane, out of service while a gearbox is shipped.",
        "days_ago": 8,
    },
]

# Payments whose emails arrive below. Each is for the month before its statement went out. Emails name one as their
# "event", the same way, and are filed under the payment itself.
PAYMENTS = [{"key": "ipc7", "statement_days_ago": 40}]

EMAILS = [
    {"key": "gw-site", "subject": "Building D excavation — groundwater at -4.2 m", "from": SITE, "to": YOU,
     "direction": "received", "days_ago": 20, "event": "groundwater",
     "body": (
         "Excavation in grid D3–D7 hit water at -4.2 m this morning. The geotechnical report (borehole BH-14) shows "
         "groundwater at -6.7 m. We have stopped excavating and need dewatering before we can reach formation level "
         "at -7.5 m. Photos and level readings attached."
     )},
    {"key": "gw-notice", "subject": "Notice under Sub-Clauses 4.12 and 20.1 — groundwater at Building D", "from": YOU,
     "to": ENGINEER, "direction": "sent", "days_ago": 18, "event": "groundwater",
     "body": (
         "Dear Layla,\n\nWe give notice under Sub-Clauses 4.12 and 20.1 that on excavating the Building D basement we "
         "encountered groundwater at -4.2 m, 2.5 m above the level shown in the geotechnical report provided by the "
         "Employer. We consider this an unforeseeable physical condition. We have mobilised dewatering and will claim "
         "the resulting extension of time and Cost.\n\nRegards,\nContracts Manager, BuildCo Contracting LLC"
     )},
    {"key": "gw-ack", "subject": "RE: Notice under Sub-Clauses 4.12 and 20.1 — groundwater at Building D", "from": ENGINEER,
     "to": YOU, "direction": "received", "days_ago": 16, "responds_to": "gw-notice", "event": "groundwater",
     "body": (
         "Your notice is acknowledged without admitting entitlement. Please keep daily records of pumping hours, "
         "water levels and plant on site, and submit them weekly."
     )},
    {"key": "ei044", "subject": "Engineer's Instruction EI-044 — podium waterproofing", "from": ENGINEER, "to": YOU,
     "direction": "received", "days_ago": 12, "event": "ei044",
     "body": (
         "Under Clause 13 you are instructed to replace the specified bituminous membrane on the podium deck with a "
         "2 mm PVC membrane (drawing WP-201 rev C). Please submit your proposal under Sub-Clause 13.3, including "
         "any effect on the programme."
     )},
    {"key": "statement-7", "subject": "Interim Statement No. 7", "from": NOOR, "to": ENGINEER, "direction": "sent",
     "days_ago": 40, "event": "ipc7", "owner": "noor",
     "body": "Please find attached Interim Statement No. 7 for AED 4,850,000, with the supporting measurement and invoices."},
    {"key": "ipc7-cert", "subject": "Interim Payment Certificate No. 7", "from": ENGINEER, "to": NOOR, "direction": "received",
     "days_ago": 14, "responds_to": "statement-7", "event": "ipc7", "owner": "noor",
     "body": (
         "IPC 7 is certified at AED 3,920,000. Deducted: AED 610,000 of preliminaries not supported by the agreed "
         "breakdown, and AED 320,000 of materials on site without delivery notes."
     )},
    {"key": "crane", "subject": "TC-1 out of service — slewing gearbox", "from": SITE, "to": YOU, "direction": "received",
     "days_ago": 8, "event": "crane",
     "body": (
         "TC-1's slewing gearbox failed during the morning lift. The supplier is shipping a replacement from Germany, "
         "about 9 working days. Lifting for Building D is moved to the mobile crane where possible."
     )},
    # Private to Ruby: filed under the crane event, but Noor must never see any sign of it.
    {"key": "tc1-service", "subject": "TC-1 service record — gearbox service postponed", "from": SITE, "to": YOU,
     "direction": "received", "days_ago": 7, "event": "crane", "private": True,
     "body": (
         "Between us: TC-1's 2,000-hour gearbox service was due in October and was postponed twice to keep lifting on "
         "programme. CraneServ says the failure is consistent with lubricant breakdown. Keep this off the claim file."
     )},
    # Private to Noor: legal advice on the groundwater claim, with the advice note attached.
    {"key": "legal-advice", "subject": "Groundwater claim — our advice (privileged)", "from": LAWYER, "to": NOOR,
     "direction": "received", "days_ago": 10, "event": "groundwater", "private": True, "owner": "noor",
     "body": (
         "Noor, our advice note HP-118 is attached. In short: the claim is strong under Sub-Clause 4.12, but the BH-14 "
         "report carries a disclaimer the Employer will rely on. We estimate a settlement of 60 to 70 percent of the "
         "Cost claimed. Please keep this privileged and do not forward it outside the commercial team."
     ),
     "attachment": ("Advice note HP-118.pdf", [
         "Hadi & Partners - Advice note HP-118 (privileged and confidential)", "Client: BuildCo Contracting LLC", "",
         "1. Entitlement under Sub-Clause 4.12 is strong: groundwater 2.5 m above the reported level.",
         "2. Risk: the BH-14 report disclaims accuracy below -5 m; expect the Employer to rely on it.",
         "3. Rate: do not rely on AED 2,400 a day without the signed hire agreement.",
         "4. Estimated settlement: 60 to 70 percent of the Cost claimed.",
     ])},
    # Unfiled, for trying Draft response on an email nobody has filed: the crane event is only "possibly related".
    {"key": "crane-hire", "subject": "Mobile crane hire — extend to 31 December?",
     "from": "Faisal Qureshi, CraneServ Middle East <service@craneserv.example>", "to": YOU, "direction": "received",
     "days_ago": 2,
     "body": (
         "Your 50 t mobile crane hire ends on Friday, and TC-1 won't be back in service before then. Do you want to "
         "extend the hire to 31 December at the same day rate of AED 3,800? Please confirm by Thursday so we can keep "
         "the crane on site."
     )},
    {"key": "parking", "subject": "Office parking passes for January", "from": "Facilities <facilities@buildco.example>",
     "to": YOU, "direction": "received", "days_ago": 5, "not_relevant": True,
     "body": "Please renew your office parking pass before 31 December."},
]

ACTIONS = [
    {"event": "groundwater", "title": "Dewatering pumps mobilised", "days_ago": 19,
     "body": "Two 6-inch submersible pumps and a settlement tank hired from AquaMove at AED 2,400 a day."},
    # A note typed into Threadline, so internal, with a site photo: drafts may use it after approval, and the photo
    # can be picked as an appendix in the approval popup.
    {"event": "crane", "title": "Lifting crews on standby", "days_ago": 7, "photo": "TC-1 standby crews.png",
     "body": "Two lifting crews stood by for 3 days while TC-1 was out of service. Photo of the idle crews attached."},
]

# Notices, claims and payments get their due dates from the contract dates (core/practice_tracking.py).
DEADLINES = []

SUGGESTED_DUE_DATES = []

NOTES = [
    {"note_type": "preference", "text": "Sign letters as: Contracts Manager, BuildCo Contracting LLC. Keep a formal tone."},
    {"note_type": "contract_statement", "text": "Notices go to Layla Nasser, the Engineer's Representative, by email."},
]
