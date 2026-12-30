"""Each workflow from start to finish, on one event, so "What's happened" can be read as the workflow itself.

The other practice events each stop at one step, to be tried. These are complete: every email is there, everything sent
is marked, the money is in an IPA, and the event is closed.
"""
from core.practice_paths import Practice
from records import services
from tracking import disputes, issues, milestones, sending, variations
from tracking.models import Issue, Payment, SentRecord

PREFIX = "Finished example: "
ENGINEER = "Omar Saleh, Resident Engineer <o.saleh@dune.example>"
VARIATION, REFUSED, CLAIM, DISPUTE, NO_COST = (f"{PREFIX}{name}" for name in (
    "variation, from notice to payment", "not accepted as a variation, then claimed", "claim with updates while it continued", "claim that ended in a dispute", "access delay that cost nothing"))
WORKFLOWS = [VARIATION, REFUSED, CLAIM, DISPUTE, NO_COST]


class Finished(Practice):
    def send(self, event, kind, subject, body, on, price=None):
        """An email you sent, marked as the document it was."""
        item = self.email(subject, body, on, sent=True, event=event)
        if kind == "price":
            return variations.record_price(self.user, event.variation, self.ago(on), *price, item=item)
        return sending.mark_sent(self.user, self.project, kind=kind, title=subject, sent_on=self.ago(on), event=event, item=item)

    def claim(self, event):
        return Issue.objects.get(event=event, kind=Issue.Kind.NOTICE)

    def next_ipa(self, days):
        """The first IPA sent after that day, which is where money agreed then was asked for."""
        sent = SentRecord.objects.filter(project=self.project, kind="statement", sent_on__gte=self.ago(days)).order_by("sent_on").first()
        return Payment.objects.get(pk=sent.payment_id)

    def close(self, event):
        event.refresh_from_db()
        services.update_event(self.user, event, status="closed")


def seed(user, project, mailbox):
    p = Finished(user, project, mailbox, ENGINEER)
    variation(p)
    refused(p)
    claim(p)
    dispute(p)
    no_cost(p)


def variation(p):
    """Notice, proposal asked for, proposal, changes, new proposal, variation order, contract changes, IPA."""
    change = variations.add(p.user, p.project, VARIATION, "Extra oxygen outlets in rooms 1 to 6, which weren't in the contract drawings.", instructed_on=p.ago(230), began="noticed")
    event = change.event
    p.send(event, "notice", "Notice under Clause 20.1: extra oxygen outlets", "We give notice under Clause 20.1. The new room layout needs six oxygen outlets that aren't in our drawings, and we consider this a variation.", 226)
    answer = p.email("RE: extra oxygen outlets", "We accept this is a change. Please send your proposal.", 220, event=event)
    variations.record_answer(p.user, change, "proposal", p.ago(220), item=answer)
    p.send(event, "price", "Proposal: extra oxygen outlets", "Our proposal for the six oxygen outlets is AED 54,000 and 5 additional days.", 212, price=("54000", 5))
    change.refresh_from_db()
    answer = p.email("RE: proposal, extra oxygen outlets", "Please revise your proposal to use the approved supplier.", 206, event=event)
    variations.record_answer(p.user, change, "revise", p.ago(206), item=answer)
    p.send(event, "price", "Revised proposal: extra oxygen outlets", "Our revised proposal is AED 48,000 and 4 additional days.", 200, price=("48000", 4))
    change.refresh_from_db()
    order = p.email("Variation Order VO-28: oxygen outlets", "Variation Order VO-28 is issued for AED 48,000 with 4 additional days.", 194, event=event)
    variations.record_order(p.user, change, p.ago(194), "VO-28", "48000", 4, item=order)
    change.refresh_from_db()
    variations.ask_for(p.user, p.next_ipa(190), change, True)
    p.close(event)


def refused(p):
    """Not accepted as a variation, talked about, claimed, agreed in part and accepted."""
    change = variations.add(p.user, p.project, REFUSED, "Louder nurse call speakers than the specification asks for.", reference="SI-05", instructed_on=p.ago(300))
    event = change.event
    p.send(event, "price", "Price for SI-05: nurse call speakers", "Our price for the louder speakers is AED 32,000 and 3 additional days.", 294, price=("32000", 3))
    change.refresh_from_db()
    no = p.email("RE: SI-05 nurse call speakers", "SI-05 is not a variation. The specification already covers these speakers.", 288, event=event)
    variations.record_answer(p.user, change, "not_variation", p.ago(288), item=no)
    variations.claim(p.user, change)
    p.send(event, "notice", "Notice under Clause 20.1: nurse call speakers", "We give notice under Clause 20.1 of our claim for the louder speakers.", 280)
    p.send(event, "claim", "Fully detailed claim: nurse call speakers", "Our fully detailed claim for AED 32,000 and 3 days is attached.", 268)
    milestones.add(p.user, event, "effects_ended", p.ago(268))
    part = p.email("Decision on your claim: nurse call speakers", "We agree AED 20,000 of your claim. The rest is rejected.", 250, event=event)
    issue = p.claim(event)
    issues.record_agreed(p.user, issue, None, "20000")
    disputes.reject(p.user, issue, part.day)
    issues.settle(p.user, issue, Issue.Outcome.REJECTION_ACCEPTED, p.ago(244))
    _asked_for(p, issue, 244)
    p.close(event)


def claim(p):
    """Notice, full claim, updates while it continues, final claim, agreed, IPA."""
    event = p.event(CLAIM, "", 290, "access_delay")
    p.email("West wing still closed to us", "The west wing is still occupied by the Employer's other contractor, so our crews can't start.", 290, sent=True, event=event)
    p.send(event, "notice", "Notice under Clause 20.1: west wing access", "We give notice under Clause 20.1 of our claim for the closed west wing.", 282)
    issues.decide_claim(p.user, p.claim(event), True)
    p.send(event, "claim", "Fully detailed claim: west wing access", "Our fully detailed claim is attached. The delay is continuing.", 252)
    p.send(event, "interim_claim", "West wing access, first monthly update", "Our updated claim is attached. The west wing is still closed.", 222)
    p.send(event, "interim_claim", "West wing access, second monthly update", "Our updated claim is attached. The west wing is still closed.", 192)
    opened = p.email("West wing handed over", "The west wing is now clear and handed over to you.", 180, event=event)
    milestones.add(p.user, event, "effects_ended", opened.day)
    p.send(event, "final_claim", "Final claim: west wing access", "Our final claim is for 21 days and AED 96,000.", 160)
    p.email("Decision on your claim: west wing access", "We agree 18 days and AED 80,000 for the west wing.", 140, event=event)
    issue = p.claim(event)
    issues.record_agreed(p.user, issue, 18, "80000")
    issues.settle(p.user, issue, Issue.Outcome.CLAIM_AGREED, p.ago(140))
    _asked_for(p, issue, 140)
    p.close(event)


def dispute(p):
    """Notice, claim, rejected, talked about, in dispute, settled, IPA."""
    event = p.event(DISPUTE, "", 330, "site_conditions")
    p.email("Old foundations under Building B", "We found old foundations under Building B that aren't in the ground report.", 330, sent=True, event=event)
    p.send(event, "notice", "Notice under Clause 20.1: old foundations", "We give notice under Clause 20.1 of our claim for removing the old foundations.", 322)
    issues.decide_claim(p.user, p.claim(event), True)
    milestones.add(p.user, event, "effects_ended", p.ago(300))
    p.send(event, "claim", "Fully detailed claim: old foundations", "Our fully detailed claim for AED 140,000 and 15 days is attached.", 295)
    no = p.email("Decision on your claim: old foundations", "Your claim is rejected. The ground report warned of this.", 270, event=event)
    issue = p.claim(event)
    disputes.reject(p.user, issue, no.day)
    p.email("RE: old foundations", "We don't agree, and suggest we meet to settle this.", 262, sent=True, event=event)
    raised = p.email("Dispute: old foundations", "We dispute your rejection of our claim for the old foundations.", 248, sent=True, event=event)
    disputes.start(p.user, issue, raised.day, "With our lawyers.")
    p.email("Settlement: old foundations", "Both sides agree to settle this dispute for AED 90,000 and 8 days.", 175, event=event)
    issues.record_agreed(p.user, issue, 8, "90000")
    issues.settle(p.user, issue, Issue.Outcome.DISPUTE_SETTLED, p.ago(175))
    _asked_for(p, issue, 175)
    p.close(event)


def no_cost(p):
    """Told the Engineer, it ended, it cost nothing, closed with no notice."""
    event = p.event(NO_COST, "", 95, "access_delay")
    p.email("Gate 2 blocked this morning", "A delivery truck is blocking Gate 2. We're using Gate 1 for now.", 95, sent=True, event=event)
    p.email("RE: Gate 2 blocked", "The truck has gone and Gate 2 is open again.", 94, event=event)
    milestones.add(p.user, event, "effects_ended", p.ago(94))
    services.update_event(p.user, event, notice_not_needed=True, first_step_not_needed=True)
    p.close(event)


def _asked_for(p, issue, days):
    from tracking import payments

    payments.ask_for_agreed(p.user, p.next_ipa(days), issue, True)
