"""Deliver the practice guide's emails straight into the practice project, as if each had been emailed.

E1 to E14 arrive from the people they're written by, and Y1 to Y4 are sent from the project's own address. Each goes
through the real intake, so it's threaded, sorted by the AI and lands in the right tab. "filed" then files every
email where the practice guide says it belongs, so the events are ready to show.
"""
from datetime import timedelta
from email.message import EmailMessage
from email.utils import format_datetime

from django.utils import timezone

from core.practice_emails import EMAILS
from records import services
from records.due_dates import refresh_due_dates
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
    return message.as_bytes()


def _file(user, project, item, expect, events):
    """File an email where the practice guide says, creating the new events it names."""
    if expect["type"] == "not_relevant":
        services.mark_not_relevant(user, item)
        return []
    if expect["type"] == "new":
        events[expect["as"]] = services.create_event(user, project, title=expect["title"], occurred_on=item.occurred_at.date())
        services.link_item(user, item, events[expect["as"]])
        return [events[expect["as"]]]
    chosen = [events[key] for key in expect["events"]] if expect.get("need") == "all" else [events[expect["events"][0]]]
    return services.file_item(user, item, chosen)


def deliver(user, project, mailbox, events, mode):
    """Receive every practice email, oldest first over the last two days. In "filed" mode, file each one too."""
    specs = [(spec, False) for spec in EMAILS] + [(spec, True) for spec in REPLIES]
    start = timezone.now() - timedelta(hours=2 * len(specs))
    touched = []
    for number, (spec, sent) in enumerate(specs):
        item, _ = receive_email(mailbox, _raw(project, mailbox.address, spec, start + timedelta(hours=2 * number), sent))
        if mode == "filed":
            touched += _file(user, project, item, spec["expect"], events)
    # Look for contract due dates in the events that gained records, as filing in the app would.
    for event in {event.pk: event for event in touched}.values():
        refresh_due_dates(str(event.pk))
    return len(specs)
