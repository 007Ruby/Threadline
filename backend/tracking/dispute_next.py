"""What's next once a claim is rejected: what to do about it, then each step this contract sets for a dispute.

Threadline follows a dispute and its dates. It never writes a dispute document or says who would win, and each step
points to the contract's own clause.
"""
from django.utils import timezone

from records.models import Deadline
from tracking import contract_dates, dispute_route, disputes, issues
from tracking.models import ContractDate, DisputeRoute
from tracking.whats_next import _chase, ago, day, item

Step = DisputeRoute.Step
# The contract date each stage relies on, asked about where it's needed.
RULES = {"rejected": "dispute_raise", "raise": "dispute_raise", "decision": "dispute_decision", "object": "dispute_objection", "talks": "dispute_talks"}


def _due(issue, rule):
    return issue.deadlines.filter(contract_rule=rule, status=Deadline.Status.OPEN).exclude(due_date=None).first()


def _until(deadline, what):
    if deadline is None:
        return ""
    late = deadline.due_date < timezone.localdate()
    return f" Your contract gave you until {day(deadline.due_date)} to {what}, so get advice now." if late else f" Your contract gives you until {day(deadline.due_date)} to {what}."


def _rejected(issue, user, base):
    on, due = disputes.dates(issue)["rejected"], _due(issue, "dispute_raise")
    agreed, claim = issues.agreed_words(issue, issue.project.currency), issue.final_claim or issue.detailed_claim
    said = f"They agreed {agreed} and rejected the rest on {day(on)}." if agreed else f"They rejected it on {day(on)}."
    chase = _chase(claim, "engineer_reply", claim.received_on or claim.sent_on, user, None, issue=issue)
    # Asked until it's answered, unless you set a day to come back to it.
    waiting = bool(claim.chase_on and claim.chase_on > timezone.localdate()) and not (due and due.due_date <= claim.chase_on)
    yield item(f"{issue.pk}-rejected", "rejected", "The Engineer rejected your claim. What now?",
               f"{said} You can keep talking to them, dispute it or accept it.{_until(due, 'raise a dispute')}", deadline=due, user=user, **{**chase, "waiting": waiting}, **base)


def _raise(issue, user, base):
    route, due = dispute_route.confirmed(issue.project), _due(issue, "dispute_raise")
    first = route.steps[0] if route else None
    how = {Step.NOTICE: "Send the other side a written notice of dispute.", Step.DECISION: f"Refer it to {dispute_route.DECIDER_WORDS[route.decider] if route else ''}."}.get(
        first, "Your contract's dispute clause says how. Read it before you send anything.")
    yield item(f"{issue.pk}-raise", "dispute", "Raise the dispute", how, subject="Raise the dispute,", deadline=due, user=user, stage="raise", **base)


def _decision(issue, user, base):
    route, due = dispute_route.confirmed(issue.project), _due(issue, "dispute_decision")
    who, late = dispute_route.DECIDER_WORDS[route.decider], due is not None and due.due_date < timezone.localdate()
    text = "The time for a decision has passed. Read what your contract says happens then." if late else f"You raised it {ago(disputes.dates(issue)['raised'])}."
    yield item(f"{issue.pk}-decision", "dispute", f"Waiting for {who} to decide", text, subject="The decision on your dispute,", deadline=due, user=user, waiting=not late,
               stage="decision", overdue=late, **base)


def _object(issue, user, base):
    route, due = dispute_route.confirmed(issue.project), _due(issue, "dispute_objection")
    who = dispute_route.DECIDER_WORDS[route.decider]
    yield item(f"{issue.pk}-object", "dispute", f"{who[0].upper()}{who[1:]} has decided. Do you accept it?" if route.decider else "There's a decision. Do you accept it?",
               f"It was decided on {day(disputes.dates(issue)['decided'])}.{_until(due, 'object')}", deadline=due, user=user, stage="object", **base)


def _talks(issue, user, base):
    route, ends = dispute_route.confirmed(issue.project), disputes.talks_end(issue)
    after = f" After that, it can go to {dispute_route.FINAL_WORDS[route.final]}." if Step.FINAL in route.steps else ""
    text = f"Your contract gives you both until {day(ends)} to settle it.{after}" if ends else "Your contract asks you both to try to settle it first."
    yield item(f"{issue.pk}-talks", "dispute", "Try to settle it together", text, waiting=True, user=user, stage="talks", **base)


def _final(issue, user, base):
    where, ends = dispute_route.FINAL_WORDS[dispute_route.confirmed(issue.project).final], disputes.talks_end(issue)
    said = f"The time to settle it ended on {day(ends)}. " if ends else ""
    yield item(f"{issue.pk}-final", "dispute", f"It can now go to {where}", f"{said}You can still settle it at any time.", user=user, stage="final", **base)


def _result(issue, user, base):
    went, route = disputes.dates(issue)["final"], dispute_route.confirmed(issue.project)
    text = f"It went to {dispute_route.FINAL_WORDS[route.final if route else '']} {ago(went)}." if went else f"You raised it {ago(disputes.dates(issue)['raised'])}."
    yield item(f"{issue.pk}-result", "dispute", "Waiting for the dispute to end", text, waiting=True, user=user, stage="result", **base)


STAGES = {"rejected": _rejected, "raise": _raise, "decision": _decision, "object": _object, "talks": _talks, "final": _final, "result": _result, "unknown": _result}


def steps(issue, user):
    """The step a rejected claim is at, and anything about the contract that has to be checked first."""
    current = disputes.stage(issue)
    if current is None:
        return
    route = dispute_route.get(issue.project)
    in_force = route if route and route.confirmed else None
    base = {"issue_id": str(issue.pk), "clause": dispute_route.clause(route), "final": dispute_route.FINAL_WORDS[in_force.final] if in_force and Step.FINAL in in_force.steps else None}
    yield from STAGES[current](issue, user, base)
    if in_force is None and current != "rejected":  # Asked once they choose to dispute it.
        yield item("dispute-route", "dispute_route", "How does your contract settle a dispute?", "")
    date = ContractDate.objects.filter(project=issue.project, rule=RULES.get(current, "")).first()
    if date and date.suggested and not contract_dates.is_confirmed(issue.project, date.rule):
        yield item(f"rule-{date.rule}", "contract_date", "", rule=date.rule)
