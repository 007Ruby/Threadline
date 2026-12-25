"""What Threadline tracks beyond single records: contract date rules, and later issues, milestones and payments."""
from django.conf import settings
from django.db import models

from core.models import ProjectOwnedModel
from tracking.rules import RULES, STARTS


class ContractDate(ProjectOwnedModel):
    """One contract date rule for a project, such as "notices within 28 days of becoming aware".

    The confirmed fields are what due dates use. "suggested" holds the AI's reading of the contract, which a person
    agrees to or edits. A rule nobody has confirmed is never used to work out a date.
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
    def usable_period(self):
        """(days, basis) when due dates can be worked out from this rule, otherwise None."""
        if self.confirmed and self.state == self.State.PERIOD and self.period_days:
            return self.period_days, self.day_basis
        return None
