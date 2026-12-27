"""One event for each way things can go that the other practice records don't already show. See tracking/paths.py.

Each suggestion here is what the AI would make from the email beside it, so every one can be tried with the AI off.
"""
from datetime import datetime, time, timedelta, timezone as dt_timezone

from django.utils import timezone

from records import services
from records.models import AISuggestion, EmailDetail, Item
from records.references import refresh_references
from tracking import disputes, issues, milestones, sending, suggestions, variations
from tracking.models import Issue

T = AISuggestion.Type
FIRST_EVENTS = ["Loading bay locked by the Employer's contractor", "Façade bracket drawing missing", "Old pipe found under Building A", "Stair nosing colour",
                "Noise limits near the hospital, more asked for", "Late delivery slots, dispute being raised"]

ANSWER_WORDS = {"agreed": "agreed", "less": "agreed for less", "not_variation": "not a variation, but do it anyway", "cancelled": "not going ahead",
                "discussing": "still discussing it", "other": "something else", "": "not clear"}


class Practice:
    """Makes events and emails on one practice project, counted back from today."""

    def __init__(self, user, project, mailbox, engineer, prefix=""):
        self.user, self.project, self.mailbox, self.engineer, self.prefix = user, project, mailbox, engineer, prefix

    def ago(self, days):
        return timezone.localdate() - timedelta(days=days)

    def email(self, subject, body, days, sent=False, event=None):
        you, them = self.mailbox.address, self.engineer
        item = Item.objects.create(project=self.project, owner=self.user, type=Item.Type.EMAIL, title=subject, body=body,
                                   occurred_at=datetime.combine(self.ago(days), time(5), tzinfo=dt_timezone.utc))
        EmailDetail.objects.create(item=item, mailbox=self.mailbox, graph_message_id=f"path-{item.pk}", internet_message_id=f"path-{item.pk}@practice.example",
                                   direction=EmailDetail.Direction.SENT if sent else EmailDetail.Direction.RECEIVED,
                                   from_to_cc={"from": you if sent else them, "to": [them if sent else you]})
        refresh_references(item)
        if event is not None:
            services.file_item(self.user, item, [event])
        return item

    def event(self, title, shows, days, kind, **more):
        return services.create_event(self.user, self.project, title=title, description=f"{self.prefix}{shows}", type=kind, aware_on=self.ago(days), occurred_on=self.ago(days), **more)

    def change(self, title, shows, days, reference="", price=None, **more):
        variation = variations.add(self.user, self.project, title, description=f"{self.prefix}{shows}", reference=reference, instructed_on=self.ago(days), **more)
        if price:
            amount, extra, sent = price
            variations.record_price(self.user, variation, self.ago(sent), amount, extra)
        return variation

    def claimed(self, title, shows, aware, sent, *, ended=True, **cause):
        """Its notice and claim have gone out."""
        event = self.event(title, shows, aware, cause.pop("kind", "other"), **cause)
        sending.mark_sent(self.user, self.project, kind="notice", title=f"Notice: {title.lower()}", sent_on=self.ago(aware - 5), event=event)
        issue = event.issues.get()
        issues.decide_claim(self.user, issue, True)
        if ended:
            milestones.add(self.user, event, "effects_ended", self.ago(sent + 3))
        if sent is not None:
            sending.mark_sent(self.user, self.project, kind="claim", title=f"Claim: {title.lower()}", sent_on=self.ago(sent), event=event)
        return Issue.objects.get(pk=issue.pk)

    def card(self, event, type, item, quote, reason, **more):
        return suggestions.propose(event, type, sources=[{"item_id": str(item.pk), "quote": quote}], reason=reason, **more)

    def sent_card(self, event, item, document, quote, reason):
        self.card(event, T.MARK_SENT, item, quote, reason, payload={"kind": document}, key=f"{document}-{item.pk}", ai_values={"sent_on": item.occurred_at.date().isoformat()})

    def answer_card(self, event, subject, body, days, quote, answer, reason):
        item = self.email(subject, body, days, event=event)
        self.card(event, T.VARIATION_ANSWERED, item, quote, reason, ai_values={"answer": answer})

    def inbox(self, subject, body, days, quote="", reason="It's about something new.", **found):
        """An unsorted email with the new event the AI suggests for it. quote shows the cause, and is empty when it isn't clear."""
        item = self.email(subject, body, days)
        AISuggestion.objects.create(project=self.project, item=item, type=T.NEW_EVENT, reason=reason, payload={
            "description": "", "occurred_on": self.ago(days).isoformat(), "type_quote": quote, "in_writing": True, **found})


def seed_first(user, project, mailbox):
    """On the first practice project: a fresh event for each cause, and three more questions about emails."""
    p = Practice(user, project, mailbox, "Layla Nasser, Engineer's Representative <l.nasser@aecom.example>")
    bay, drawing, pipe, nosing, noise, slots = FIRST_EVENTS

    # Nothing has been sent on these three, so each shows its first step and its notice.
    p.email("Loading bay still locked", "The Employer's fit-out contractor has locked the loading bay, so we can't bring in any steel.", 3,
            event=p.event(bay, "The Employer's fit-out contractor locked the loading bay.", 3, "access_delay"))
    p.email("Façade brackets, drawing F-118", "We still don't have drawing F-118 for the façade brackets, which was due last week.", 5, sent=True,
            event=p.event(drawing, "Drawing F-118 was due last week and hasn't arrived.", 5, "information_delay"))
    p.email("Pipe under Building A", "The excavator uncovered an old pipe under Building A that isn't on any survey drawing.", 2, sent=True,
            event=p.event(pipe, "An old pipe that isn't on any survey drawing.", 2, "site_conditions"))

    told = p.change(nosing, "The Engineer asked for yellow stair nosings while on site.", 6, in_writing=False).event
    written = p.email("Stair nosings, Building B", "As discussed on site, please change the stair nosings in Building B to yellow.", 1, event=told)
    p.card(told, T.IN_WRITING, written, "please change the stair nosings in Building B to yellow", "This puts what you were told on site in writing.")

    claim = p.claimed(noise, "The hospital's noise limits cut the working day.", 55, 20, type_name="Working limits")
    more = p.email("Your noise limits claim", "Please send your daily labour records for the noise limits claim so we can assess it.", 2, event=claim.event)
    p.card(claim.event, T.DETAILS_ASKED, more, "Please send your daily labour records", "They need these before they can assess your claim.", issue=claim, key=f"details-{more.pk}")

    late = p.claimed(slots, "The Employer cut the delivery slots, and the claim was rejected.", 90, 50, type_name="Delivery limits")
    disputes.start(user, late, p.ago(12))
    raised = p.email("Notice of dispute: delivery slots", "We dispute your rejection of our claim for the reduced delivery slots.", 1, sent=True, event=late.event)
    p.card(late.event, T.DISPUTE_STEP, raised, "We dispute your rejection of our claim", "You sent this after the claim was rejected.", issue=late,
           payload={"step": "raised"}, key="raised", ai_values={"happened_on": raised.occurred_at.date().isoformat()})


def seed_every_step(user, project, mailbox):
    """On the second practice project: the rest of the paths, each saying which one it shows."""
    p = Practice(user, project, mailbox, "Omar Saleh, Resident Engineer <o.saleh@dune.example>", prefix="Practice: ")

    # What the Engineer can answer, as the AI reads it.
    for title, ref, body, quote, answer, reason in (
        ("Bin store relocation", "SI-20", "We agree AED 24,000 and 2 additional days for SI-20.", "We agree AED 24,000 and 2 additional days", "agreed", "They agree the price and time you asked for."),
        ("Nurse station glass", "SI-21", "We assess SI-21 at AED 15,000, with no extension of time.", "We assess SI-21 at AED 15,000", "less", "They agree less than you asked for."),
        ("Extra floor drains", "SI-22", "The drains are already in the specification, so SI-22 is not a variation. Please proceed.", "SI-22 is not a variation", "not_variation", "They say it's already in the contract."),
        ("Fish tank in reception", "SI-23", "The Employer has decided not to go ahead with the fish tank.", "decided not to go ahead", "cancelled", "They say the change isn't going ahead."),
        ("Signage lighting", "SI-24", "We'd like to meet next week to go through your price for SI-24.", "go through your price for SI-24", "discussing", "They want to talk about the price."),
        ("Door closers", "SI-25", "Please get two more quotes for SI-25 before we look at it again.", "Please get two more quotes", "other", "They want something from you before they answer."),
        ("Ceiling fans", "SI-26", "Noted on SI-26. Let's keep an eye on the programme.", "Noted on SI-26", "", "They replied to your price, but it isn't clear what they decided."),
    ):
        variation = p.change(title, f"an email looks like this answer: {ANSWER_WORDS[answer]}.", 16, ref, price=("24000", 2, 12))
        p.answer_card(variation.event, f"RE: {ref} {title.lower()}", body, 1, quote, answer, reason)
    changed = p.change("Wall protection rails", "the Engineer changed an answer you'd already recorded.", 30, "SI-27", price=("28000", 2, 26))
    variations.record_answer(user, changed, "not_variation", p.ago(15))
    p.answer_card(changed.event, "SI-27, revised response", "On review, we accept SI-27 as a variation and agree AED 28,000 and 2 additional days.", 1, "we accept SI-27 as a variation",
                  "agreed", "It changes the answer they gave before.")

    # What an email you sent can be.
    query = p.event("Skirting detail not shown", "an email you sent looks like your RFI.", 7, "information_delay")
    p.sent_card(query, p.email("RFI-09: skirting detail", "Please confirm the skirting detail at the curved wall.", 4, sent=True, event=query), "rfi", "Please confirm the skirting detail", "You're asking the Engineer for missing information.")
    sinks = p.change("Lower sinks in the play area", "an email you sent looks like your confirmation of a verbal instruction.", 5, in_writing=False).event
    p.sent_card(sinks, p.email("Confirming your instruction on the sinks", "We confirm that you instructed us today to lower the play area sinks.", 4, sent=True, event=sinks), "confirmation",
                "We confirm that you instructed us today", "It puts what you were told in writing.")
    gate = p.claimed("Delivery gate shared with the school", "an email you sent looks like your claim.", 38, None, ended=False, type_name="Shared access")
    p.sent_card(gate.event, p.email("Fully detailed claim: delivery gate", "Our fully detailed claim for the shared delivery gate is attached.", 1, sent=True, event=gate.event), "claim", "Our fully detailed claim", "It says the claim is attached.")
    pump = p.claimed("Shared pump room", "an email you sent looks like an update to your claim.", 80, 35, ended=False, type_name="Shared access")
    p.sent_card(pump.event, p.email("Pump room claim, monthly update", "Our updated claim for the shared pump room is attached, as the effects continue.", 1, sent=True, event=pump.event), "interim_claim", "Our updated claim", "The effects continue, and this updates the claim.")
    scaffold = p.claimed("Neighbour's scaffold", "an email you sent looks like your final claim.", 90, 45, ended=False, type_name="Work next door")
    milestones.add(user, scaffold.event, "effects_ended", p.ago(10))
    p.sent_card(scaffold.event, p.email("Final claim: neighbour's scaffold", "Our final claim is attached, now that the scaffold is down.", 1, sent=True, event=scaffold.event), "final_claim", "Our final claim is attached", "The effects have ended, and this is the final claim.")

    # A dispute moving on.
    for title, step, subject, body, quote, sent, steps in (
        ("Site fence moved", "decided", "Dispute board decision: site fence", "The board has decided that the Contractor is entitled to 4 days.", "The board has decided", False, {"raised": 40}),
        ("Shared crane hours", "objected", "Notice of dissatisfaction: crane hours", "We are dissatisfied with the board's decision on the crane hours.", "We are dissatisfied with the board's decision", True, {"raised": 60, "decided": 9}),
        ("Early opening of the pharmacy", "final", "Request for arbitration: pharmacy opening", "The request for arbitration has been filed.", "request for arbitration has been filed", True, {"raised": 190, "decided": 110, "objected": 90}),
        ("Weekend working ban", "ended", "Settlement of the weekend working dispute", "Both sides agree to settle the weekend working dispute for AED 40,000.", "agree to settle the weekend working dispute", False, {"raised": 190, "decided": 110, "objected": 90, "final": 30}),
    ):
        rejected = steps["raised"] + 10
        issue = p.claimed(title, "an email shows the dispute has moved on.", rejected + 60, rejected + 25, type_name="Employer's limits")
        disputes.start(user, issue, p.ago(rejected))
        for name, days in steps.items():
            disputes.record(user, issue, name, p.ago(days))
        item = p.email(subject, body, 1, sent=sent, event=issue.event)
        if step == "ended":
            p.card(issue.event, T.SETTLED_CHECK, item, quote, "It says both sides have settled.", issue=issue, ai_values={"outcome": "dispute_ended"})
        else:
            p.card(issue.event, T.DISPUTE_STEP, item, quote, "This is the step your dispute was waiting for.", issue=issue, payload={"step": step}, key=step,
                   ai_values={"happened_on": item.occurred_at.date().isoformat()})

    # You knew earlier than the date held, before any notice has gone out.
    ramp = p.event("Ramp closed by the utility company", "an email shows you knew sooner, which moves your notice date.", 6, "access_delay")
    earlier = p.email("Ramp closed from today", "The utility company closed the ramp this morning.", 9, sent=True, event=ramp)
    p.card(ramp, T.OUT_OF_DATE, earlier, "closed the ramp this morning", "You wrote about it three days before the date Threadline holds.",
           changes=[{"field": "aware_on", "label": "Became aware", "current": p.ago(6).isoformat(), "proposed": p.ago(9).isoformat()}])
    # Over before it cost anything.
    lift = p.event("Goods lift out of use", "it ended with nothing open, so it can be closed.", 12, "access_delay")
    services.update_event(user, lift, notice_not_needed=True, first_step_not_needed=True)
    milestones.add(user, lift, "effects_ended", p.ago(11))

    # Emails still to sort, one for each cause.
    p.inbox("North entrance closed", "The north entrance is closed until Thursday, so we can't get the glass in.", 1, "The north entrance is closed until Thursday", title="North entrance closed", type="access_delay")
    p.inbox("X-ray room drawing", "The X-ray room drawing you promised for Monday hasn't arrived.", 1, "drawing you promised for Monday hasn't arrived", title="X-ray room drawing late", type="information_delay")
    p.inbox("Trench at grid C4", "We hit rock at grid C4 that isn't in the ground report.", 0, "We hit rock at grid C4", title="Rock at grid C4", type="site_conditions")
    p.inbox("Sandstorm yesterday", "The sandstorm stopped all outside work yesterday.", 0, "The sandstorm stopped all outside work", title="Sandstorm stopped outside work", type="other", type_name="Severe weather")
    p.inbox("Site walk with Omar", "Omar told us on site to move the mirrors in the therapy room. Nothing in writing yet.", 0, "Omar told us on site to move the mirrors", title="Therapy room mirrors moved", type="variation", in_writing=False)
    p.inbox("Second floor behind", "The second floor is two weeks behind. We need to talk about why.", 0, title="Second floor running late", type=None)
