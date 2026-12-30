"""What's next once a claim is rejected: what to do about it, or that it's in dispute. Then Threadline steps back."""
from django.utils import timezone

from records.models import Deadline
from tracking import contract_dates, disputes, issues
from tracking.models import ContractDate
from tracking.whats_next import _chase, day, item


def _due(issue):
    return issue.deadlines.filter(contract_rule=disputes.RULE, status=Deadline.Status.OPEN).exclude(due_date=None).first()


def _until(deadline):
    if deadline is None:
        return ""
    if deadline.due_date < timezone.localdate():
        return f" Your contract gave you until {day(deadline.due_date)} to challenge it, so get advice now."
    return f" Your contract gives you until {day(deadline.due_date)} to challenge it."


def _rejected(issue, user, base):
    on, due = disputes.dates(issue)["rejected"], _due(issue)
    agreed, claim = issues.agreed_words(issue, issue.project.currency), issue.final_claim or issue.detailed_claim
    said = f"They agreed {agreed} and rejected the rest on {day(on)}." if agreed else f"They rejected it on {day(on)}."
    chase = _chase(claim, "engineer_reply", claim.received_on or claim.sent_on, user, None, issue=issue)
    # Asked until it's answered, unless you set a day to come back to it.
    waiting = bool(claim.chase_on and claim.chase_on > timezone.localdate()) and not (due and due.due_date <= claim.chase_on)
    yield item(f"{issue.pk}-rejected", "rejected", "The Engineer rejected your claim. What now?",
               f"{said} You can accept it, keep talking or challenge it.{_until(due)}", deadline=due, user=user, **{**chase, "waiting": waiting}, **base)
    date = ContractDate.objects.filter(project=issue.project, rule=disputes.RULE).first()
    if date and date.suggested and not contract_dates.is_confirmed(issue.project, date.rule):
        yield item(f"rule-{date.rule}", "contract_date", "", rule=date.rule)


def _in_dispute(issue, user, base):
    note = f" {issue.dispute_note}" if issue.dispute_note else ""
    # Always waiting, so it never comes up on Today: nothing here is Threadline's to follow.
    yield item(f"{issue.pk}-dispute", "in_dispute", f"In dispute since {day(disputes.dates(issue)['in_dispute'])}",
               f"{disputes.NOT_TRACKED}{note}", waiting=True, user=user, **base)


STAGES = {"rejected": _rejected, "in_dispute": _in_dispute}


def steps(issue, user):
    now = disputes.stage(issue)
    if now:
        yield from STAGES[now](issue, user, {"issue_id": str(issue.pk)})
