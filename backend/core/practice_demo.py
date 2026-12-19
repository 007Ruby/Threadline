"""Deliver the practice emails straight into each person's mailbox, as if each had been emailed.

Ruby's mailbox gets E1 to E14 and her own sent emails Y1 to Y4. Noor's gets N1 to N9: copies of E3 and E9 (the same
Message-ID, because she was copied in), a forward of E8, her own records, a phishing email and a reply she sent.
Each goes through the real intake, so it's threaded, sorted by the AI, checked for duplicates and lands in the
right tab. "filed" then files every email where the practice seed guide says it belongs, by the person who owns it.
"""
from datetime import timedelta
from email.message import EmailMessage
from email.utils import format_datetime

from django.utils import timezone

from core.practice_emails import EMAILS
from core.scanned_pdf import scanned_pdf
from core.simple_pdf import simple_pdf
from records import services
from records.due_dates import refresh_due_dates
from records.facts import refresh_facts
from records.intake import receive_email

ENGINEER = "Layla Nasser <l.nasser@engineer.example>"
SENDERS = {
    "E1": ENGINEER, "E2": ENGINEER, "E3": ENGINEER, "E5": ENGINEER, "E10": ENGINEER,
    "E4": "Faisal Qureshi <service@craneserv.example>",
    "E6": "Khalid Rahman <k.rahman@sama.example>",
    "E7": "Emirates Rebar Trading <sales@emiratesrebar.example>",
    "E8": "Hamad, Site team <site@buildco.example>",
    "E9": "AquaMove Pump Hire <accounts@aquamove.example>",
    "E11": "Big 5 Construct <events@big5.example>",
    "E12": "Parcel delivery <noreply@parcels.example>",
    "E13": "BuildCo HR <hr@buildco.example>",
    "E14": "DocuSign <dse@docusign-secure-review.example>",
}

# Letters that arrive as PDF attachments, so the demo shows Threadline reading them.
ATTACHED = {
    "E5": ("EI-047 Lobby floor finish.pdf", [
        "AECOM Middle East Ltd. - Engineer's Instruction No. EI-047", "Project: Reem Gardens - Package 3",
        "To: BuildCo Contracting LLC", "",
        "Under Clause 13 of the Conditions of Contract you are instructed to replace the specified",
        "600 x 600 porcelain tiles in the ground-floor lobbies of Towers A and B with 20 mm honed",
        "Omani marble, as shown on drawing ID-410 rev B.", "",
        "Submit your proposal under Sub-Clause 13.3, including programme effect and price.",
        "Layla Nasser, Engineer's Representative",
    ]),
    "E9": ("INV-2291 AquaMove.pdf", [
        "AquaMove Pump Hire LLC - Tax Invoice INV-2291", "Customer: BuildCo Contracting LLC, Building D site", "",
        "2 x 6-inch submersible pumps and 1 x settlement tank", "Hire period: 21 days at AED 2,400 per day",
        "Subtotal: AED 50,400.00", "VAT 5%: AED 2,520.00", "Total due: AED 52,920.00", "Payment terms: 30 days",
    ]),
}

NOOR = "Noor Khalil <{noor}>"
RUBY = "Contracts manager <{ruby}>"

# Daily pumping hours for the scanned log: two pumps running around the clock for 21 days.
PUMP_DAYS = [f"Day {day:2d}: pumps P1 and P2, 48 hours, D3 -{4.1 + day / 100:.2f} m, D7 -{4.3 + day / 100:.2f} m" for day in range(1, 22)]

# N1 to N9: Noor Khalil's mailbox. A copy ("same_as") arrives with the original, with its Message-ID and sender.
NOOR_EMAILS = [
    {"key": "N1", "same_as": "E3", "to": f"{RUBY}, {NOOR}", "expect": {"type": "duplicate", "of": "E3"}},
    {"key": "N2", "same_as": "E9", "to": f"{RUBY}, {NOOR}", "expect": {"type": "duplicate", "of": "E9"}},
    {"key": "N3", "after": "E8", "from": "Hamad, Site team <site@buildco.example>", "to": NOOR,
     "subject": "FW: Level 12 transfer slab — still no reinforcement drawings",
     "body": "Noor, FYI for costing the standby.\n\n---------- Forwarded message ----------\n",  # E8's text is appended.
     "forwards": "E8", "expect": {"type": "duplicate", "of": "E8"}},
    {"key": "N4", "from": "BuildCo Stores <stores@buildco.example>", "to": NOOR,
     "subject": "IPC 7 materials — delivery notes DN-5512 to DN-5530",
     "body": "Noor, the signed delivery notes for the IPC 7 materials on site are attached, with the yard photos. "
             "Rebar AED 236,600 and blockwork AED 83,400, AED 320,000 in total.",
     "attachment": ("Delivery notes DN-5512-5530.pdf", [
         ["BuildCo Stores - Delivery notes DN-5512 to DN-5530", "For IPC 7 materials on site", "",
          "DN-5512 to DN-5524: 182 t rebar, Emirates Rebar Trading, AED 236,600",
          "DN-5525 to DN-5530: blockwork, Gulf Blocks, AED 83,400", "Total: AED 320,000",
          "Stored in the laydown yard, photographs ref. YARD-07 to YARD-19"],
         ["Signed on receipt by the BuildCo storekeeper", "All notes countersigned by the site engineer."],
     ]), "expect": {"type": "existing", "events": ["ipc7"]}},
    {"key": "N5", "from": "Hamad, Site team <site@buildco.example>", "to": NOOR,
     "subject": "Pumping logs, Building D, 18 Nov to 8 Dec",
     "body": "Noor, the scanned pumping logs are attached. They show AquaMove's discounted rate, so I've not sent them "
             "to the Engineer.",
     "scanned": ("Pumping log BD-Nov.pdf", [
         ["Building D dewatering - pumping log, 18 Nov to 8 Dec", "AquaMove rate (confidential): AED 1,950 per day", "",
          *PUMP_DAYS[:11]],
         [*PUMP_DAYS[11:], "", "Total: 1,008 pump hours over 21 days"],
     ]), "expect": {"type": "existing", "events": ["groundwater"], "private": True}},
    {"key": "N6", "from": "Emirates Rebar Trading <sales@emiratesrebar.example>", "to": NOOR,
     "subject": "Order confirmed before 20 December — current price held",
     "body": "Dear Noor,\n\nWe confirm your order of 140 t of rebar at the current price of AED 2,650 a tonne, AED 371,000 "
             "excluding VAT, received before the 20 December cut-off.\n\nSales team, Emirates Rebar Trading LLC",
     "expect": {"type": "existing", "events": ["rebar"]}},
    {"key": "N7", "from": "AquaMove Accounts <accounts@aquamove-billing.example>", "to": NOOR,
     "subject": "Bank details changed for INV-2291 — action needed today",
     "body": "Our bank details have changed. To avoid late payment fees on INV-2291, sign in at "
             "https://aquamove-secure-pay.example/verify within 24 hours to confirm the new account before paying.",
     "expect": {"type": "not_relevant"}},
    {"key": "N8", "from": "FitLife Gyms <hello@fitlife.example>", "to": NOOR, "subject": "Your membership renews next week",
     "body": "Your annual membership renews on 1 January. No action is needed to keep training.",
     "expect": {"type": "not_relevant"}},
    {"key": "N9", "sent": True, "replies_to": "E3", "to": "Layla Nasser <l.nasser@engineer.example>",
     "subject": "RE: IPC 7 deductions — what we need to release them",
     "body": "Dear Layla,\n\nThe signed delivery notes DN-5512 to DN-5530 and the yard photographs for the AED 320,000 of "
             "materials are attached, for certification in IPC 8.\n\nNoor Khalil, Quantity Surveyor, BuildCo",
     "expect": {"type": "existing", "events": ["ipc7"]}},
]

SIGN = "\n\nContracts Manager, BuildCo Contracting LLC"
# Y1 to Y4: the contracts manager's own emails, for the You tab. Replies name the email they answer.
REPLIES = [
    {"key": "Y1", "replies_to": "E1", "to": ENGINEER, "subject": "RE: Building D dewatering — weekly records",
     "body": "Dear Layla,\n\nNoted. The pumping logs and standpipe readings for the last two weeks will be with you by "
             "Thursday, and weekly from then on." + SIGN,
     "expect": {"type": "existing", "events": ["groundwater"]}},
    {"key": "Y2", "replies_to": "E5", "to": ENGINEER, "subject": "RE: Engineer's Instruction EI-047 — lobby floor finish",
     "body": "Dear Layla,\n\nWe acknowledge EI-047. The Omani marble has a lead time of about ten weeks, which may affect "
             "the lobby finishes programme. Our proposal under Sub-Clause 13.3 will follow within 14 days." + SIGN,
     "expect": {"type": "existing", "events": ["ei047"]}},
    {"key": "Y3", "to": ENGINEER, "subject": "Notice of claim under Sub-Clause 20.1 — closure of the northern access road",
     "body": "Dear Layla,\n\nWe give notice under Sub-Clause 20.1 that the Employer closed the northern access road from "
             "10 to 14 December for its sales launch. Deliveries over 30 tonnes could not reach the Site, which delayed "
             "the Level 12 works. We consider this an impediment caused by the Employer under Sub-Clause 8.4(e) and will "
             "claim an extension of time and Cost. Particulars will follow." + SIGN,
     "expect": {"type": "existing", "events": ["access"]}},
    {"key": "Y4", "to": "Omar <omar@uni.example>", "subject": "Lunch Thursday?",
     "body": "Are you free for lunch on Thursday? There's a new place near the office.",
     "expect": {"type": "not_relevant"}},
]


def _message_id(project, key):
    return f"<practice-{project.pk}-{key}@buildco.example>"


def _raw(project, address, spec, sent_at, sent):
    message = EmailMessage()
    message["From"] = f"Contracts manager <{address}>" if sent else SENDERS[spec["key"]]
    message["To"] = spec["to"] if sent else address
    message["Subject"] = spec["subject"]
    message["Message-ID"] = _message_id(project, spec["key"])
    if spec.get("replies_to"):
        message["In-Reply-To"] = _message_id(project, spec["replies_to"])
    message["Date"] = format_datetime(sent_at)
    message.set_content(spec["body"])
    if spec["key"] in ATTACHED:
        name, lines = ATTACHED[spec["key"]]
        message.add_attachment(simple_pdf([lines]), maintype="application", subtype="pdf", filename=name)
    return message.as_bytes()


def _noor_raw(project, noor, ruby, spec, sent_at):
    """One of Noor's emails. A copy keeps the original's sender, subject, text, attachment and Message-ID."""
    fill = lambda text: text.replace("{noor}", noor.address).replace("{ruby}", ruby.address)  # noqa: E731
    if spec.get("same_as"):
        original = next(e for e in EMAILS if e["key"] == spec["same_as"])
        raw = EmailMessage()
        raw["From"], raw["To"], raw["Subject"] = SENDERS[original["key"]], fill(spec["to"]), original["subject"]
        raw["Message-ID"], raw["Date"] = _message_id(project, original["key"]), format_datetime(sent_at)
        raw.set_content(original["body"])
        if original["key"] in ATTACHED:
            name, lines = ATTACHED[original["key"]]
            raw.add_attachment(simple_pdf([lines]), maintype="application", subtype="pdf", filename=name)
        return raw.as_bytes()
    raw = EmailMessage()
    raw["From"] = f"Noor Khalil <{noor.address}>" if spec.get("sent") else spec["from"]
    raw["To"], raw["Subject"] = fill(spec["to"]), spec["subject"]
    raw["Message-ID"], raw["Date"] = _message_id(project, spec["key"]), format_datetime(sent_at)
    if spec.get("replies_to"):
        raw["In-Reply-To"] = _message_id(project, spec["replies_to"])
    body = spec["body"]
    if spec.get("forwards"):
        original = next(e for e in EMAILS if e["key"] == spec["forwards"])
        body += "\n".join(f"> {line}" for line in original["body"].splitlines())
    raw.set_content(body)
    if spec.get("attachment"):
        name, pages = spec["attachment"]
        raw.add_attachment(simple_pdf(pages), maintype="application", subtype="pdf", filename=name)
    if spec.get("scanned"):
        name, pages = spec["scanned"]
        raw.add_attachment(scanned_pdf(pages), maintype="application", subtype="pdf", filename=name)
    return raw.as_bytes()


def _file(user, project, item, expect, events):
    """File an email where the practice guide says, creating the new events it names."""
    if expect["type"] == "not_relevant":
        services.mark_not_relevant(user, item)
        return []
    if expect["type"] == "duplicate":
        services.mark_duplicate(user, item, received[expect["of"]])
        return []
    if expect["type"] == "new":
        events[expect["as"]] = services.create_event(user, project, title=expect["title"], occurred_on=item.occurred_at.date())
        services.link_item(user, item, events[expect["as"]])
        return [events[expect["as"]]]
    chosen = [events[key] for key in expect["events"]] if expect.get("need") == "all" else [events[expect["events"][0]]]
    return services.file_item(user, item, chosen, private=bool(expect.get("private")))


def _timeline():
    """Every practice email in arrival order, as (spec, whose, sent). Copies arrive with their originals."""
    copies = {spec["same_as"]: spec for spec in NOOR_EMAILS if spec.get("same_as")}
    forwards = {spec["after"]: spec for spec in NOOR_EMAILS if spec.get("after")}
    order = []
    for spec in EMAILS:
        order.append((spec, "ruby", False))
        if spec["key"] in copies:
            order.append((copies[spec["key"]], "noor", False))
        if spec["key"] in forwards:
            order.append((forwards[spec["key"]], "noor", False))
    order += [(spec, "noor", False) for spec in NOOR_EMAILS if not spec.get("same_as") and not spec.get("after") and not spec.get("sent")]
    order += [(spec, "ruby", True) for spec in REPLIES]
    order += [(spec, "noor", True) for spec in NOOR_EMAILS if spec.get("sent")]
    return order


received = {}  # Each email by key, as it arrived, so a copy can be marked a duplicate of its original.


def deliver(user, project, mailbox, events, mode, colleague=None):
    """Receive every practice email, oldest first over the last two days. In "filed" mode, its owner files it too.

    colleague is Noor's mailbox. Without it, only Ruby's emails are delivered.
    """
    order = [step for step in _timeline() if colleague is not None or step[1] == "ruby"]
    start = timezone.now() - timedelta(hours=2 * len(order))
    touched, read = [], []
    received.clear()
    for number, (spec, whose, sent) in enumerate(order):
        at = start + timedelta(hours=2 * number)
        if whose == "ruby":
            item, _ = receive_email(mailbox, _raw(project, mailbox.address, spec, at, sent))
            owner = user
        else:
            item, _ = receive_email(colleague, _noor_raw(project, colleague, mailbox, spec, at))
            owner = colleague.user
        received[spec["key"]] = item
        if mode == "filed":
            if spec["expect"]["type"] == "not_relevant" and item.not_relevant:
                continue  # The AI or the phishing check already set it aside.
            added = _file(owner, project, item, spec["expect"], events)
            touched += added
            read += [(event, item) for event in added]
    # Read each filed email for facts, as filing in the app would, so the fact sheets are ready to review.
    for event, item in read:
        refresh_facts(str(event.pk), str(item.pk))
    # Look for contract due dates in the events that gained records, as filing in the app would.
    for event in {event.pk: event for event in touched}.values():
        refresh_due_dates(str(event.pk))
    return len(order)
