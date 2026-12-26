"""What Threadline tracks beyond single records: contract date rules, and later issues, milestones and payments."""
from django.conf import settings
from django.db import models

from core.models import ProjectOwnedModel
from tracking.rules import RULES, STARTS


class ContractDate(ProjectOwnedModel):
    """One contract date rule for a project, such as "notices within 28 days of becoming aware".

    The confirmed fields are what due dates use. "suggested" holds the AI's reading of the contract, which a person
    agrees to or edits. A rule nobody has confirmed is never used to work out a date.

    state is what the contract says. Where it gives no number, period_days can still hold a person's own target.
    """

    class State(models.TextChoices):
        PERIOD = "period", "A fixed period"
        NO_FIXED_PERIOD = "no_fixed_period", "No fixed period"
        NOT_FOUND = "not_found", "Not found in the contract"

    class DayBasis(models.TextChoices):
        CALENDAR = "calendar", "Calendar days"
        WORKING = "working", "Working days"

    rule = models.CharField(max_length=30, choices=[(rule.key, rule.label) for rule in RULES])
    state = models.CharField(max_length=20, choices=State.choices, blank=True)  # Empty until confirmed.
    period_days = models.PositiveIntegerField(null=True, blank=True)
    day_basis = models.CharField(max_length=10, choices=DayBasis.choices, default=DayBasis.CALENDAR)
    counted_from = models.CharField(max_length=20, choices=list(STARTS.items()), blank=True)
    # Where the period comes from. The label and quote are copies, so they survive a new contract version.
    source_chunk = models.ForeignKey("contracts.ContractChunk", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    source_label = models.CharField(max_length=300, blank=True)
    source_quote = models.TextField(blank=True)
    confirmed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    confirmed_at = models.DateTimeField(null=True, blank=True)
    # True when a manager typed the values rather than agreeing to the AI's reading.
    entered_by_hand = models.BooleanField(default=False)
    # The AI's reading: {"state", "period_days", "day_basis", "counted_from", "chunk_id", "label", "quote", "reason"}.
    suggested = models.JSONField(default=dict, blank=True)
    # A member who can't edit asked a manager to look. Cleared when a manager confirms.
    asked_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    asked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["project", "rule"], name="one_contract_date_per_rule")]

    @property
    def confirmed(self):
        return self.confirmed_by_id is not None and bool(self.state)

    @property
    def entered_by(self):
        """Who typed the period, or None when it's the AI's reading of the contract that someone accepted."""
        if not (self.confirmed and self.entered_by_hand):
            return None
        return self.confirmed_by.display_name or self.confirmed_by.username

    @property
    def target(self):
        """(days, basis) someone set for themselves where the contract gives no number. A guide, so never late."""
        if self.confirmed and self.state != self.State.PERIOD and self.period_days:
            return self.period_days, self.day_basis
        return None

    @property
    def set_by(self):
        return (self.confirmed_by.display_name or self.confirmed_by.username) if self.confirmed else None

    @property
    def clause(self):
        """The clause behind the period, or None. For a typed period, the clause the AI read is there to compare."""
        read = self.suggested if self.entered_by and not self.source_quote and self.suggested.get("quote") else None
        if read:
            return {"chunk_id": read.get("chunk_id"), "label": read.get("label", ""), "quote": read["quote"]}
        if not (self.source_label or self.source_quote):
            return None
        return {"chunk_id": str(self.source_chunk_id) if self.source_chunk_id else None, "label": self.source_label, "quote": self.source_quote}

    @property
    def usable_period(self):
        """(days, basis) when due dates can be worked out from this rule, otherwise None."""
        if self.confirmed and self.state == self.State.PERIOD and self.period_days:
            return self.period_days, self.day_basis
        return None


class DisputeRoute(ProjectOwnedModel):
    """What a dispute goes through under this project's contract, in order. Contracts differ, so nothing is assumed.

    "suggested" holds the AI's reading, with the clause it comes from. The other fields are set once a person accepts
    it or a manager enters the steps by hand.
    """

    class Step(models.TextChoices):
        NOTICE = "notice", "A written notice of dispute"
        DECISION = "decision", "Someone decides it"
        TALKS = "talks", "Talks to settle it"
        FINAL = "final", "A final decision"

    class Decider(models.TextChoices):
        BOARD = "board", "A dispute board"
        ADJUDICATOR = "adjudicator", "An adjudicator"
        ENGINEER = "engineer", "The Engineer"
        OTHER = "other", "Someone else"

    class Final(models.TextChoices):
        ARBITRATION = "arbitration", "Arbitration"
        COURT = "court", "Court"

    steps = models.JSONField(default=list, blank=True)
    decider = models.CharField(max_length=20, choices=Decider.choices, blank=True)  # Only with a decision step.
    final = models.CharField(max_length=20, choices=Final.choices, blank=True)  # Only with a final step.
    # A copy, as on a contract date, so it survives a new contract version.
    source_chunk = models.ForeignKey("contracts.ContractChunk", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    source_label = models.CharField(max_length=300, blank=True)
    source_quote = models.TextField(blank=True)
    confirmed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    confirmed_at = models.DateTimeField(null=True, blank=True)
    entered_by_hand = models.BooleanField(default=False)
    # {"steps", "decider", "final", "chunk_id", "label", "quote", "reason"}
    suggested = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["project"], name="one_dispute_route_per_project")]

    @property
    def confirmed(self):
        return self.confirmed_by_id is not None and bool(self.steps)


class ContractReading(ProjectOwnedModel):
    """The latest time Threadline read the contract for its dates, so it's read once by itself and people can see how it went."""

    class State(models.TextChoices):
        READING = "reading", "Reading the contract"
        DONE = "done", "Read"
        FAILED = "failed", "The AI service didn't answer"
        NOT_SET_UP = "not_set_up", "The AI isn't set up"

    state = models.CharField(max_length=12, choices=State.choices, default=State.READING)
    started_at = models.DateTimeField()
    found = models.PositiveIntegerField(default=0)
    # The rules it looked for. When Threadline learns a new one, the contract is read again by itself.
    rules = models.JSONField(default=list, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["project"], name="one_contract_reading_per_project")]


class Payment(ProjectOwnedModel):
    """One month's payment: what was asked, certified and paid. Made each month from the confirmed statement date.

    Its stage and status are worked out from what's recorded, never typed. It ends when the certified amount is in
    and a person confirms it.
    """

    month = models.DateField(help_text="The first day of the month the statement covers.")
    asked_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    certified_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    certified_on = models.DateField(null=True, blank=True)
    # The tax invoice for what was certified. Its amount includes VAT, so it's what the Employer owes.
    invoice_number = models.CharField(max_length=50, blank=True)
    invoice_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    # Set when a person says no tax invoice is needed for this payment.
    invoice_not_needed = models.BooleanField(default=False)
    # Where its emails, notices and drafts live. Made with the payment, and never listed as an event.
    file = models.OneToOneField("records.Event", null=True, blank=True, on_delete=models.CASCADE, related_name="payment")
    # The event that claims this payment's refused work, when there is one. See tracking/linked_claims.py.
    event = models.ForeignKey("records.Event", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    closed_on = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["project", "month"], name="one_payment_per_month")]

    @property
    def title(self):
        return f"{self.month:%B %Y} payment"

    def save(self, *args, **kwargs):
        if self.file_id is None:
            from records.models import Event

            self.file = Event.files.create(project_id=self.project_id, title=self.title, is_payment=True)
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        file = self.file
        result = super().delete(*args, **kwargs)
        if file is not None:
            file.delete()
        return result


class PaymentLine(ProjectOwnedModel):
    """An amount on the IPC that isn't paid: a normal deduction, or work the Engineer refused."""

    company_parent = "payment"

    class Kind(models.TextChoices):
        RETENTION = "retention", "Retention"
        ADVANCE_RECOVERY = "advance_recovery", "Advance payment recovery"
        MATERIALS_RECOVERY = "materials_recovery", "Materials on site recovery"
        OTHER_DEDUCTION = "other_deduction", "Other agreed deduction"
        REFUSED = "refused", "Work the Engineer refused"

    class Decision(models.TextChoices):
        OPEN = "open", "Not decided"
        ACCEPTED = "accepted", "Accepted"
        ASK_LATER = "ask_later", "Ask again later"
        EVENT = "event", "Pursued in an event"

    payment = models.ForeignKey(Payment, on_delete=models.CASCADE, related_name="lines")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    decision = models.CharField(max_length=10, choices=Decision.choices, default=Decision.OPEN)  # Refused work only.

    def save(self, *args, **kwargs):
        self.project_id = self.payment.project_id
        super().save(*args, **kwargs)


class PaymentReceipt(ProjectOwnedModel):
    company_parent = "payment"

    payment = models.ForeignKey(Payment, on_delete=models.CASCADE, related_name="receipts")
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    received_on = models.DateField()
    added_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")

    def save(self, *args, **kwargs):
        self.project_id = self.payment.project_id
        super().save(*args, **kwargs)


class Variation(ProjectOwnedModel):
    """A change to the work: what was instructed, what was asked for it, and what the Engineer agreed.

    Its stage is worked out from what's recorded, never typed. When the two sides don't agree, the rest is claimed in
    an event of its own, linked both ways. The money agreed is asked for in a monthly statement, so Payments tracks it.
    """

    class Answer(models.TextChoices):
        AGREED = "agreed", "Agreed"
        LESS = "less", "Not agreed"

    title = models.CharField(max_length=300)
    description = models.TextField(blank=True)
    reference = models.CharField(max_length=50, blank=True)  # Such as "EI-044", as the correspondence calls it.
    instructed_on = models.DateField(null=True, blank=True)
    # False until there's a written instruction. Many contracts want one, or your confirmation of what was said.
    in_writing = models.BooleanField(default=True)
    # The price and time asked for. The day they were sent is on the sent record.
    asked_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    asked_days = models.PositiveIntegerField(null=True, blank=True)
    # The Engineer's answer, and what they agreed: all of it, or their own figures.
    answer = models.CharField(max_length=10, choices=Answer.choices, blank=True)
    answered_on = models.DateField(null=True, blank=True)
    agreed_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    agreed_days = models.PositiveIntegerField(null=True, blank=True)
    # A person decided to take the Engineer's figures. Claiming the rest is shown by the event instead.
    rest_accepted = models.BooleanField(default=False)
    # A person said this change needs no notice.
    notice_not_needed = models.BooleanField(default=False)
    # The payment whose statement asked for what was agreed.
    asked_for_in = models.ForeignKey(Payment, null=True, blank=True, on_delete=models.SET_NULL, related_name="variations")
    # Where its emails and drafts live. Made with the variation, and never listed as an event.
    file = models.OneToOneField("records.Event", null=True, blank=True, on_delete=models.CASCADE, related_name="variation")
    # The event that protects or claims what wasn't agreed. See tracking/linked_claims.py.
    event = models.ForeignKey("records.Event", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    closed_on = models.DateField(null=True, blank=True)

    def save(self, *args, **kwargs):
        """The file carries the same title and description, as filing, search and drafting read them there."""
        from records.models import Event

        if self.file_id is None:
            self.file = Event.files.create(project_id=self.project_id, title=self.title, description=self.description, is_variation=True)
        elif (self.file.title, self.file.description) != (self.title, self.description):
            self.file.title, self.file.description = self.title, self.description
            self.file.save(update_fields=["title", "description", "updated_at"])
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        file = self.file
        result = super().delete(*args, **kwargs)
        if file is not None:
            file.delete()
        return result


class SentRecord(ProjectOwnedModel):
    """A document the contractor sent: a published notice, claim or RFI, or a sent email or letter marked as one.

    Threadline never sends anything. A person marks it sent, by hand or by accepting a suggestion, with the date it
    went out. Marking it sent completes the matching due date, and adds one row to the trail (or labels the email).
    """

    class Kind(models.TextChoices):
        NOTICE = "notice", "Notice"
        CLAIM = "claim", "Detailed claim"
        INTERIM_CLAIM = "interim_claim", "Interim claim"
        FINAL_CLAIM = "final_claim", "Final claim"
        RFI = "rfi", "RFI"
        STATEMENT = "statement", "Statement"
        INVOICE = "invoice", "Tax invoice"
        RESPONSE = "response", "Response"
        PRICE = "price", "Price and time"
        CONFIRMATION = "confirmation", "Confirmation of an instruction"
        SUSPENSION = "suspension", "Notice of suspension"
        TERMINATION = "termination", "Notice of termination"

    class Method(models.TextChoices):
        EMAIL = "email", "Email"
        LETTER = "letter", "Letter"
        HAND = "hand", "By hand"
        PORTAL = "portal", "Project portal"
        OTHER = "other", "Other"

    event = models.ForeignKey("records.Event", null=True, blank=True, on_delete=models.CASCADE, related_name="sent_records")
    payment = models.ForeignKey(Payment, null=True, blank=True, on_delete=models.CASCADE, related_name="sent_records")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    title = models.CharField(max_length=300)
    sent_on = models.DateField()
    recipient = models.CharField(max_length=200, blank=True)
    method = models.CharField(max_length=10, choices=Method.choices, default=Method.EMAIL)
    # The date the other side received it, when it's known. Some periods run from receipt.
    received_on = models.DateField(null=True, blank=True)
    # The day someone chose to be reminded to chase a reply. It's a reminder, never a deadline.
    chase_on = models.DateField(null=True, blank=True)
    publication = models.OneToOneField("drafting.Publication", null=True, blank=True, on_delete=models.SET_NULL, related_name="sent_record")
    # A sent email or uploaded letter that is this document. Its trail row is labelled rather than repeated.
    item = models.OneToOneField("records.Item", null=True, blank=True, on_delete=models.SET_NULL, related_name="sent_record")
    # The due date marking it sent completed, so undoing reopens exactly that one.
    completed_deadline = models.ForeignKey("records.Deadline", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    marked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")


class Milestone(ProjectOwnedModel):
    """One line on the trail, from a fixed list, such as "Effects ended". Shown only once a person approved it.

    Correcting its date moves the due dates counted from it. Undoing keeps the row, hidden, for the history.
    """

    class Kind(models.TextChoices):
        BECAME_AWARE = "became_aware", "Became aware"
        EFFECTS_ENDED = "effects_ended", "Effects ended"
        RFI_ANSWERED = "rfi_answered", "RFI answered"
        CLAIM_AGREED = "claim_agreed", "Claim agreed"
        CLAIM_REJECTED = "claim_rejected", "Claim rejected"
        NO_CLAIM_NEEDED = "no_claim_needed", "No claim needed"
        SETTLED = "settled", "Settled"
        REOPENED = "reopened", "Reopened"
        CERTIFIED = "certified", "Certified"
        PAID = "paid", "Paid"
        CLOSED = "closed", "Closed"
        WORK_SUSPENDED = "work_suspended", "Work suspended"
        WORK_RESUMED = "work_resumed", "Work resumed"
        CONTRACT_TERMINATED = "contract_terminated", "Contract terminated"
        INSTRUCTED = "instructed", "Told to make the change"
        VARIATION_AGREED = "variation_agreed", "Price and time agreed"
        VARIATION_LESS = "variation_less", "Not agreed"
        DISPUTE_RAISED = "dispute_raised", "Dispute raised"
        DISPUTE_DECIDED = "dispute_decided", "Dispute decided"
        DISPUTE_OBJECTED = "dispute_objected", "Objection sent"
        DISPUTE_FINAL = "dispute_final", "Went to the final decision"

    event = models.ForeignKey("records.Event", null=True, blank=True, on_delete=models.CASCADE, related_name="milestones")
    payment = models.ForeignKey(Payment, null=True, blank=True, on_delete=models.CASCADE, related_name="milestones")
    kind = models.CharField(max_length=30, choices=Kind.choices)
    on_date = models.DateField()
    added_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    undone_at = models.DateTimeField(null=True, blank=True)


# Which milestones an event can have, and which a payment can have. Suspension is about payment, so it stays there.
EVENT_MILESTONES = [
    "became_aware", "effects_ended", "rfi_answered", "claim_agreed", "claim_rejected", "no_claim_needed", "settled",
    "reopened",
]
# How far a dispute has got. They come from its own steps, and are corrected on the trail like any other.
DISPUTE_MILESTONES = ["dispute_raised", "dispute_decided", "dispute_objected", "dispute_final"]
# The ones a person adds to a payment. The others come from its own steps.
PAYMENT_CHOICES = ["work_suspended", "work_resumed", "contract_terminated"]
PAYMENT_MILESTONES = ["certified", "paid", "closed", "work_suspended", "work_resumed", "contract_terminated"]


class Issue(ProjectOwnedModel):
    """Something on an event that needs seeing through: a notice and its claim, or a question asked in an RFI.

    It starts when a person accepts a suggestion or writes the document. Its stage is worked out from what has
    happened, never typed. Anyone can settle or reopen it, with their name and the date kept. Ignoring it never
    closes it.
    """

    class Kind(models.TextChoices):
        NOTICE = "notice", "Notice and claim"
        QUESTION = "question", "Question (RFI)"
        SUSPENSION = "suspension", "Notice of suspension"
        TERMINATION = "termination", "Notice of termination"

    class Outcome(models.TextChoices):
        NO_CLAIM_NEEDED = "no_claim_needed", "No claim needed"
        CLAIM_AGREED = "claim_agreed", "Claim agreed"
        REJECTION_ACCEPTED = "rejection_accepted", "Rejection accepted"
        DISPUTE_ENDED = "dispute_ended", "Dispute ended"
        DROPPED = "dropped", "Dropped"
        ANSWERED = "answered", "Answered"
        FIXED = "fixed", "Fixed"

    event = models.ForeignKey("records.Event", on_delete=models.CASCADE, related_name="issues")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    # When the contractor became aware. Pre-filled from the earliest record until a person confirms it.
    aware_on = models.DateField(null=True, blank=True)
    aware_confirmed = models.BooleanField(default=False)
    notice = models.ForeignKey(SentRecord, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # "Do you want to claim?": empty until answered.
    wants_claim = models.BooleanField(null=True, blank=True)
    detailed_claim = models.ForeignKey(SentRecord, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # While the effects continue, interim claims follow; once they end, the final claim.
    last_interim = models.ForeignKey(SentRecord, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    final_claim = models.ForeignKey(SentRecord, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # The Engineer rejected some or all of the claim and the contractor disputes it, so the issue stays open. How far
    # that has got is on the trail (see tracking/disputes.py).
    rejection_disputed = models.BooleanField(default=False)
    # What the Engineer agreed, in full or in part. Money agreed still has to be asked for in a monthly statement.
    agreed_days = models.PositiveIntegerField(null=True, blank=True)
    agreed_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    asked_for_in = models.ForeignKey(Payment, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # A question: the RFI sent, and the answer once the person confirms it.
    rfi = models.ForeignKey(SentRecord, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    answer_item = models.ForeignKey("records.Item", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    answered_on = models.DateField(null=True, blank=True)
    # Suspension or termination: the notice sent, the reason picked, and whether the problem was fixed in time.
    warning = models.ForeignKey(SentRecord, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reason = models.CharField(max_length=30, blank=True)
    not_fixed = models.BooleanField(default=False)
    outcome = models.CharField(max_length=20, choices=Outcome.choices, blank=True)
    settled_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    settled_on = models.DateField(null=True, blank=True)
    started_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")

    @property
    def settled(self):
        return bool(self.outcome)
