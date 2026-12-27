"""One event at each step of a notice, a claim and a dispute, each saying which step it shows."""
from core.practice_drafts import draft
from records import services
from tracking import disputes, issues, milestones, sending
from tracking.models import Issue

K = Issue.Kind
# What caused each one. The rest are Other.
CAUSES = {
    "Late access to the plant room": "access_delay", "Road works at the entrance": "access_delay", "Permit held up": "access_delay",
    "Ceiling height unclear": "information_delay", "Floor levels don't match": "information_delay", "Door numbers missing": "information_delay",
    "Water main burst": "site_conditions", "Heritage wall found": "site_conditions", "Basement flooding": "site_conditions", "Ground beam clash": "site_conditions",
    "Design change to the lobby": "variation", "Extra fireproofing": "variation", "Drainage redesign": "variation",
}


def seed(user, project, ago):
    def event(title, shows, days):
        """An event with its first record, which is when you became aware."""
        kind, _, name = CAUSES.get(title, "other: Outside our control").partition(": ")
        made = services.create_event(user, project, title=title, description=f"Practice: {shows}", type=kind, type_name=name)
        services.file_item(user, services.create_manual_item(user, project, f"Site diary: {title.lower()}", f"{title}, recorded on site.", ago(days)), [made])
        return made

    def claimed(title, shows, aware, sent, *, ended=True, chase=None):
        """Its notice and claim have gone out."""
        made = event(title, shows, aware)
        issue = issues.start(user, made, K.NOTICE)
        issues.confirm_aware(user, issue, ago(aware))
        if ended:
            milestones.add(user, made, "effects_ended", ago(sent + 3))
        sending.mark_sent(user, project, kind="notice", title=f"Notice: {title.lower()}", sent_on=ago(aware - 5), event=made)
        claim = sending.mark_sent(user, project, kind="claim", title=f"Claim: {title.lower()}", sent_on=ago(sent), event=made)
        if chase is not None:
            sending.remind(user, claim, chase)
        return Issue.objects.get(pk=issue.pk)

    def disputed(title, shows, rejected, **steps):
        """steps are days ago: raised, decided, objected and final."""
        issue = claimed(title, shows, rejected + 60, rejected + 25)
        disputes.start(user, issue, ago(rejected))
        for name, days in steps.items():
            disputes.record(user, issue, name, ago(days))
        return issue

    def settled(issue, outcome, days, extra=None, amount=None):
        if extra or amount:
            issues.record_agreed(user, issue, extra, amount)
        issues.settle(user, issue, outcome, ago(days))

    # Before a claim: a notice to write, one being written, one published but not sent, and an RFI being written.
    issues.start(user, event("Water main burst", "a notice is due.", 8), K.NOTICE)
    dust = event("Dust complaint next door", "the notice is being written.", 6)
    issues.start(user, dust, K.NOTICE)
    draft(user, dust, "notice", "Notice: dust complaint", "We give notice under Clause 20.1 that the complaint has stopped work on the east side.")
    keys = event("Late access to the plant room", "the notice is published, and waiting to be sent.", 10)
    issues.start(user, keys, K.NOTICE)
    draft(user, keys, "notice", "Notice: plant room access", "We give notice under Clause 20.1 that the plant room was handed over late.", published=True)
    ceiling = event("Ceiling height unclear", "an RFI is being written.", 3)
    issues.start(user, ceiling, K.QUESTION)
    draft(user, ceiling, "rfi", "RFI: ceiling height", "Please confirm the ceiling height in the treatment rooms.")
    # A sent RFI you've set your own target for, as the contract gives no number of days.
    sending.mark_sent(user, project, kind="rfi", title="RFI-05: floor levels", sent_on=ago(14), event=event("Floor levels don't match", "an RFI has passed your own target.", 15))
    asked = event("Door numbers missing", "its RFI has been answered.", 30)
    sending.mark_sent(user, project, kind="rfi", title="RFI-04: door numbers", sent_on=ago(28), event=asked)
    issues.answer(user, asked.issues.get(), ago(21))
    no_claim = event("Generator hire", "no claim was needed after the notice.", 40)
    sending.mark_sent(user, project, kind="notice", title="Notice: generator hire", sent_on=ago(35), event=no_claim)
    issues.decide_claim(user, no_claim.issues.get(), False)

    # A claim: its effects continue, its reply is late, or you asked to be reminded about it today.
    claimed("Neighbour's crane overhead", "the effects continue, so updates to the claim are due.", 60, 32, ended=False)
    claimed("Power supply delayed", "the Engineer's reply is late.", 85, 50)
    claimed("Storm damage to the roof", "a reminder about the reply comes up today.", 40, 15, chase=ago(0))

    # Rejected, and what you can do about it.
    disputes.reject(user, claimed("Permit held up", "the claim was rejected, and you haven't decided what to do.", 80, 45), ago(3))
    part = claimed("Design change to the lobby", "part of the claim was agreed and the rest rejected.", 80, 45)
    issues.record_agreed(user, part, 4, "30000")
    disputes.reject(user, part, ago(5))
    disputes.reject(user, claimed("Road works at the entrance", "you're still talking, with a reminder next week.", 70, 40, chase=ago(-7)), ago(4))
    settled(claimed("Lift delivered late", "you accepted the rejection.", 90, 50), "rejection_accepted", 8)
    settled(claimed("Noise restrictions", "you dropped the claim.", 90, 50), "dropped", 12)

    # In dispute, at each step this contract sets.
    disputed("Ground beam clash", "you're disputing the rejection, and haven't raised it yet.", 6)
    disputed("Heritage wall found", "the dispute board is deciding.", 40, raised=30)
    disputed("Imported tiles held at port", "the dispute board's decision is late.", 110, raised=95)
    disputed("Extra fireproofing", "the board has decided, and you can accept or object.", 80, raised=65, decided=5)
    disputed("Basement flooding", "you objected, and both sides are trying to settle.", 120, raised=100, decided=45, objected=30)
    disputed("Employer's kitchen supplier", "the time to settle is over, so it can go to arbitration.", 200, raised=180, decided=100, objected=80)
    disputed("Drainage redesign", "it's in arbitration.", 260, raised=240, decided=160, objected=140, final=30)
    settled(disputed("Fuel price rise", "the dispute ended, with money to ask for.", 150, raised=130, decided=60), "dispute_ended", 10, 5, "65000")

    # Events to tidy up: one that's really a payment, one that's really a variation, one closed, and one in the Bin.
    event("Interim Payment Certificate No. 3 query", "it reads like a payment, so it asks to move.", 7)
    event("Site Instruction SI-03: door handles", "it reads like a change to the work, so it asks to be a variation.", 9)
    done = event("Site office moved", "it's closed.", 100)
    services.update_event(user, done, status="closed")
    services.bin_event(user, event("Duplicate of the storm event", "it's in the Bin.", 40))
