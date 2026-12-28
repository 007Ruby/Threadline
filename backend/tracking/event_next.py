"""What an event needs from the day it's opened, before anything has been sent: the first step, and the notice.

Both are worked out from what caused it, with no AI. The notice comes up straight away, because its clock starts on the
day you became aware and doesn't wait for anyone's answer. An event with a cause of its own name (Other) gets neither:
there, a suggestion comes only when a record says it costs time or money. Either can be turned down.
"""
from django.utils import timezone

from records.models import Event
from tracking import contract_dates, issues, variations
from tracking import why as why_date
from tracking.models import ContractDate, Issue, SentRecord
from tracking.whats_next import day, document, item

LATE_NOTICE = "The time for giving notice has passed, which can cost you the claim. Send it now, say why it's late, and get advice."
Cause = Event.Type
PROMPTED = (Cause.VARIATION, Cause.ACCESS_DELAY, Cause.INFORMATION_DELAY, Cause.SITE_CONDITIONS)
# A variation's own first step depends on how you were told. See tracking/variation_next.py.
FIRST = {
    Cause.ACCESS_DELAY: ("Tell the Engineer you can't get in", "Say what's blocked and since when, and ask when you'll get in."),
    Cause.INFORMATION_DELAY: ("Ask the Engineer for what's missing", "Say what you need, or what doesn't match, and when you need it by."),
    Cause.SITE_CONDITIONS: ("Tell the Engineer what you found", "Describe it, add photos, and ask what they want you to do."),
}
TELL_THEM = "It tells the Engineer you think this is a change, and keeps your right to claim."
SAID = {"not_variation": "The Engineer says this isn't a variation.", "cancelled": "If the change already cost you something, you can still claim it."}


def notice_needed(event):
    """Whether a notice may still be needed. It stops once there's a notice, or the price and time are agreed."""
    if event.type not in PROMPTED or event.status == Event.Status.CLOSED or event.notice_not_needed:
        return False
    if event.issues.filter(kind=Issue.Kind.NOTICE).exists():
        return False
    variation = variations.of(event)
    return variation is None or variations.unanswered_notice(variation)


def first_step_needed(event):
    if event.type not in FIRST or event.status == Event.Status.CLOSED or event.first_step_not_needed:
        return False
    # A notice tells the Engineer what happened too. Missing information still has to be asked for.
    tells = [SentRecord.Kind.RFI] if event.type == Cause.INFORMATION_DELAY else [SentRecord.Kind.RFI, SentRecord.Kind.NOTICE]
    return not (event.issues.filter(kind=Issue.Kind.QUESTION).exists() or event.sent_records.filter(kind__in=tells).exists())


def explain(event):
    """How the notice's due date is worked out, or None while the contract's period or the day isn't known."""
    aware = issues.first_aware(event)
    return contract_dates.count(event.project, "notice", {"aware": aware, "instructed": aware}, "aware")


def _no_notice_asked_for(project):
    date = ContractDate.objects.filter(project=project, rule="notice").first()
    return bool(date and date.confirmed and date.state == ContractDate.State.NOT_FOUND and not date.period_days)


def _asked_for(event):
    variation = variations.of(event)
    days = variation.asked_days if variation else None
    return "the extra day" if days == 1 else f"the {days} extra days" if days else "extra time and money"


def _notice(event, user):
    due, what, aware = (explain(event) or {}).get("due"), _asked_for(event), issues.first_aware(event)
    if due and due < timezone.localdate():
        text = LATE_NOTICE
    else:
        until = f"If you don't give notice by {day(due)}, you could lose the right to claim." if due else "A notice keeps your right to claim."
        variation = variations.of(event)
        why = SAID.get(variation.answer, "The Engineer hasn't agreed this yet.") if variation else f"You became aware of this on {day(aware)}." if aware else ""
        if variation and variation.began == "noticed" and not variation.answer:
            why = TELL_THEM
        text = f"{why} {until} You don't have to claim later.".strip()
        if aware is None:
            text += " Say when you became aware, so its date can be counted."
    yield item(f"{event.pk}-protect", "protect", f"Protect your right to {what}", text, subject=f"Protect your right to {what},", short=f"{event.title}: give notice",
               due=due, why=why_date.of_notice(event), document="notice", progress=document(event, user, "notice"), aware_on=aware)


def steps(event, user):
    if first_step_needed(event):
        title, text = FIRST[event.type]
        yield item(f"{event.pk}-first", "first", title, text, short=f"{event.title}: tell the Engineer", document="rfi", progress=document(event, user, "rfi"))
    if notice_needed(event) and not _no_notice_asked_for(event.project):
        yield from _notice(event, user)
        if not contract_dates.is_confirmed(event.project, "notice"):
            yield item("rule-notice", "contract_date", "", rule="notice")


def dates(project, user, first, last):
    """Each notice due in the range, for the calendar, until it becomes a due date of its own."""
    for event in Event.objects.filter(project=project, type__in=PROMPTED, status=Event.Status.OPEN, binned_at__isnull=True).order_by("-created_at"):
        for step in steps(event, user):
            if step["due_date"] and first <= step["due_date"] <= last:
                yield event, step, step["why"]
