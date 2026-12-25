"""What's next: the few things an event needs, most urgent first. Often there's nothing, and that's fine.

Two sources feed it. Cards are something noticed in an email, which a person accepts or dismisses. Steps are worked out
by code from what has been sent and the contract's dates. Events don't all go the same way, so only the step an event
is at now shows, never a track to follow.
"""
from datetime import timedelta

from django.utils import timezone

from drafting.models import Draft
from records.models import Deadline, ItemEventLink
from records.selectors import deadline_source
from records.visibility import link_shared
from tracking import issues, suggestions
from tracking.checks import check_event
from tracking.models import ContractDate, Issue
from tracking.rules import STARTS

SOON_DAYS = 21  # A due date this close comes before anything without one.


def day(value):
    return f"{value.day} {value:%B}"


def _clause(date):
    if date is None or not (date.source_label or date.source_quote):
        return None
    return {"chunk_id": str(date.source_chunk_id) if date.source_chunk_id else None, "label": date.source_label, "quote": date.source_quote}


def why_due(deadline, user):
    """Everything behind a due date: the contract's words, the record that started it, and the count."""
    if not deadline.contract_rule:
        source = deadline_source(deadline, user)
        return {"clause": source["clause"], "record": source["start_record"], "start": deadline.start_date, "start_label": "",
                "days": deadline.period_days, "basis": deadline.day_basis, "due": deadline.calculated_due_date, "origin": source["origin"],
                "reason": deadline.override_reason}
    rule = ContractDate.objects.filter(project=deadline.event.project, rule=deadline.contract_rule).first()
    link = (
        ItemEventLink.objects.filter(event=deadline.event, unlinked_at__isnull=True, item__occurred_at__date=deadline.start_date)
        .filter(link_shared()).select_related("item").order_by("item__occurred_at").first()
    )
    record = {"item_id": str(link.item_id), "event_id": str(deadline.event_id), "title": link.item.title, "date": deadline.start_date} if link else None
    return {"clause": _clause(rule), "record": record, "start": deadline.start_date, "start_label": STARTS.get(deadline.starts_from, ""),
            "days": deadline.period_days, "basis": deadline.day_basis, "due": deadline.calculated_due_date, "origin": "contract",
            "reason": deadline.override_reason}


def document(event, user, kind):
    """How far the person's own document has got: written, published, or not started. Drafts stay private to them."""
    draft = (
        Draft.objects.filter(event=event, author=user, kind=kind)
        .exclude(publications__sent_record__isnull=False).order_by("-created_at").first()
    )
    if draft is None:
        return {"state": "new"}
    publication = draft.publications.order_by("-number").first()
    if publication is not None:
        return {"state": "published", "draft_id": str(draft.pk), "publication_id": str(publication.pk)}
    return {"state": "draft", "draft_id": str(draft.pk)}


def item(id, kind, title, text="", *, due=None, deadline=None, user=None, waiting=False, **extra):
    """One thing. subject reads with its due date ("Notice due in 5 days"); title is used when there's no date."""
    return {
        "id": id, "kind": kind, "title": title, "text": text, "due_date": deadline.due_date if deadline else due,
        "deadline_id": str(deadline.pk) if deadline else None, "date_changed": bool(deadline and deadline.due_date_override),
        "why": why_due(deadline, user) if deadline else None, "waiting": waiting, **extra,
    }


def _open(issue, rule):
    return issue.deadlines.filter(contract_rule=rule, status=Deadline.Status.OPEN).exclude(due_date=None).order_by("due_date").first()


def _notice_steps(issue, user):
    event, stage = issue.event, issues.stage(issue)
    base = {"issue_id": str(issue.pk), "user": user}
    sent = f"Your notice went out on {day(issue.notice.sent_on)}. " if issue.notice else ""
    if stage == "notice":
        yield item(f"{issue.pk}-notice", "write", "Send a notice", "It protects your right to more time or money. You don't have to claim later.",
                   subject="Notice", deadline=_open(issue, "notice"), document="notice", progress=document(event, user, "notice"),
                   decline={"label": "Not needed", "action": "settle", "body": {"outcome": "no_claim_needed"}}, **base)
    elif stage == "want_claim":
        due = _open(issue, "detailed_claim")
        until = f"A full claim would be due by {day(due.due_date)}." if due else ""
        yield item(f"{issue.pk}-want", "want_claim", "Do you want to claim?", sent + until, **base)
    elif stage == "detailed_claim":
        due = _open(issue, "detailed_claim")
        until = f"The contract gives you until {day(due.due_date)} to send the full claim." if due else "The full claim comes next."
        yield item(f"{issue.pk}-claim", "write", "Send the fully detailed claim", sent + until, subject="Fully detailed claim", deadline=due,
                   document="claim", progress=document(event, user, "claim"),
                   decline={"label": "Not needed", "action": "claim", "body": {"wants_claim": False}}, **base)
    elif stage == "interim":
        yield item(f"{issue.pk}-interim", "write", "Keep the claim up to date", "The effects continue, so interim claims follow until they end.",
                   subject="Next interim claim", deadline=_open(issue, "interim_claims"), document="claim",
                   progress=document(event, user, "claim"), can_end_effects=True, **base)
    elif stage == "final_claim":
        yield item(f"{issue.pk}-final", "write", "Send the final claim", f"The effects ended on {day(issues.effects_ended(issue))}.",
                   subject="Final claim", deadline=_open(issue, "final_claim"), document="claim", progress=document(event, user, "claim"),
                   decline={"label": "Not needed", "action": "settle", "body": {"outcome": "dropped"}}, **base)
    elif stage == "reply":
        due = _open(issue, "engineer_reply")
        late = due is not None and due.due_date < timezone.localdate()
        claim = issue.final_claim or issue.detailed_claim
        text = "The Engineer rejected the claim and you dispute it." if issue.rejection_disputed else f"Your claim went out on {day(claim.sent_on)}."
        yield item(f"{issue.pk}-reply", "outcome", "Waiting for the Engineer's reply", text, subject="The Engineer's reply",
                   deadline=due, waiting=not late, follow_up_item_id=str(claim.item_id) if claim.item_id else None,
                   disputed=issue.rejection_disputed, **base)
    if not issue.aware_confirmed and issue.aware_on:
        yield item(f"{issue.pk}-aware", "aware", f"Did you become aware on {day(issue.aware_on)}?",
                   "That's the date of the first record here. Your due dates count from it.", aware_on=issue.aware_on, **base)


def _question_steps(issue, user):
    base = {"issue_id": str(issue.pk), "user": user}
    if issue.rfi is None:
        yield item(f"{issue.pk}-rfi", "write", "Send your RFI", "Ask the Engineer what's unclear or missing.", document="rfi",
                   progress=document(issue.event, user, "rfi"),
                   decline={"label": "Not needed", "action": "settle", "body": {"outcome": "dropped"}}, **base)
        return
    due = _open(issue, "rfi_reply")
    late = due is not None and due.due_date < timezone.localdate()
    yield item(f"{issue.pk}-answer", "answer", "Waiting for an answer", f"“{issue.rfi.title}” went out on {day(issue.rfi.sent_on)}.",
               subject="The answer to your RFI", deadline=due, waiting=not late,
               follow_up_item_id=str(issue.rfi.item_id) if issue.rfi.item_id else None, **base)


def _loose_due_dates(event, user, covered):
    """Due dates someone added by hand, or accepted on their own. One a step already covers isn't shown twice."""
    for deadline in event.deadlines.filter(status=Deadline.Status.OPEN, issue__isnull=True).exclude(due_date=None).order_by("due_date"):
        action = deadline.action.lower()
        if "claim" in covered and "detailed claim" in action:
            continue
        yield item(str(deadline.pk), "due", deadline.action, subject=deadline.action, deadline=deadline, user=user)


def order(entry):
    """Late and soon first, then questions, then later dates, then checks on dates, then what others owe you."""
    due, today = entry["due_date"], timezone.localdate()
    if entry["waiting"]:
        return 4, due or today
    if due and due <= today + timedelta(days=SOON_DAYS):
        return 0, due
    if entry["kind"] in ("aware", "contract_date"):
        return 3, today
    return (2 if due else 1), due or today


def for_event(event, user):
    """The event's list, most urgent first, with what's settled so it can be reopened."""
    if event.binned_at is not None:
        return {"items": [], "settled": []}
    check_event(event)
    found = list(event.issues.filter(kind__in=[Issue.Kind.NOTICE, Issue.Kind.QUESTION]).select_related("event", "notice", "detailed_claim", "final_claim", "rfi").order_by("created_at"))
    open_issues = [issue for issue in found if not issue.settled]
    cards = [suggestions.card(s, user) for s in suggestions.pending(event.project, user, event)]
    says_sent = {s["document"] for s in cards if s["type"] == "mark_sent"}
    steps = []
    for issue in open_issues:
        steps += _notice_steps(issue, user) if issue.kind == Issue.Kind.NOTICE else _question_steps(issue, user)
    # "Is this your notice?" answers "Send a notice", so only the question shows.
    steps = [s for s in steps if not (s["kind"] == "write" and s["document"] in says_sent)]
    asked = {s.get("document") for s in steps}
    # Once a notice or RFI is under way, the card that suggested it has done its job.
    cards = [c for c in cards if not (c["type"] in ("notice_needed", "late_answer_notice") and "notice" in asked)]
    entries = [
        item(c["id"], "card", c["title"], c["reason"], due=c["due_date"], card=c) for c in cards
    ] + steps + list(_loose_due_dates(event, user, asked | ({"claim"} if any(s["kind"] == "want_claim" for s in steps) else set())))
    rule = next((r for r in (issues.rule_needed(i) for i in open_issues) if r), None)
    if rule:
        entries.append(item(f"rule-{rule}", "contract_date", "", rule=rule))
    if found and not open_issues and event.status == "open" and not cards:
        entries.append(item("close", "close", "Close this event?", "Everything here is settled."))
    return {
        "items": sorted(entries, key=order),
        "settled": [{"issue_id": str(i.pk), "label": i.get_outcome_display(), "on": i.settled_on, "kind": i.kind} for i in found if i.settled],
    }
