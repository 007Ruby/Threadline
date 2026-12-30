"""What's next: the few things an event or payment needs, most urgent first. Often there's nothing, and that's fine.

Two sources feed it. Cards are something noticed in an email, which a person accepts or dismisses. Steps are worked out
by code from what has been sent and the contract's dates. Events don't all go the same way, so only the step an event
is at now shows, never a track to follow.
"""
from datetime import timedelta

from django.utils import timezone

from drafting.models import Draft
from projects.access import can_manage
from records.models import AISuggestion, Deadline
from records.visibility import link_shared
from tracking import ai_problems, contract_dates, disputes, issues, milestones, payments, suggestions, variations
from tracking import why as why_date
from tracking.checks import check_event
from tracking.linked_claims import aware_words
from tracking.moving import blocker, likely_payment, looks_like_payment, looks_like_variation
from tracking.models import DISPUTE_OUTCOMES, Issue, Payment, PaymentLine

T = AISuggestion.Type
SOON_DAYS = 21  # A due date this close comes before anything without one.


def day(value):
    return f"{value.day} {value:%B}"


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


def item(id, kind, title, text="", *, due=None, deadline=None, user=None, waiting=False, why=None, target_why=None, holder=None, **extra):
    """One thing. holder is who has to act, "engineer" or "employer", when it isn't you. subject reads with its due date ("Notice due in 5 days"); title is used when there's no date."""
    return {
        "id": id, "kind": kind, "title": title, "text": text, "due_date": deadline.due_date if deadline else due,
        "deadline_id": str(deadline.pk) if deadline else None, "date_changed": bool(deadline and deadline.due_date_override),
        "why": why_date.of_deadline(deadline, user) if deadline else why or target_why, "waiting": waiting, "holder": holder, **extra,
    }


def ago(value):
    """"on 3 December, 23 days ago", so it's clear how long you've waited without anyone setting a limit."""
    days = (timezone.localdate() - value).days
    since = {0: "today", 1: "yesterday"}.get(days, f"{days} days ago") if days >= 0 else ""
    return f"on {day(value)}" + (f", {since}" if since else "")


def _own_email(sent, user):
    """Your own email behind something sent, which a follow-up can answer. Without one there's a message to copy instead."""
    mine = sent is not None and sent.item_id and sent.item.type == "email" and sent.item.owner_id == user.pk and not sent.item.binned_at
    return str(sent.item_id) if mine else None


def _chase(sent, rule, start, user, deadline_on, **on):
    """Something sent that needs a reply. It can always be chased. It's late only when a real deadline has passed.

    It comes up on Today once it's late, or from the day someone asked to be reminded, or from their own target.
    """
    today = timezone.localdate()
    late = deadline_on is not None and deadline_on < today
    if sent is None:
        return {"waiting": not late, "chase": None, "follow_up_item_id": None, "reminded": False, "target_why": None}
    target = contract_dates.target_for(sent.project, rule, start) if deadline_on is None else None
    from_day = sent.chase_on or (target["on"] if target else None)
    reminded = not late and from_day is not None and from_day <= today
    return {
        "waiting": not late and not reminded, "reminded": reminded, "follow_up_item_id": _own_email(sent, user),
        "target_why": why_date.of_target(sent.project, rule, start, target, **on) if target else None,
        "chase": {"sent_id": str(sent.pk), "title": sent.title, "sent_on": sent.sent_on, "remind_on": sent.chase_on, "target": target},
    }


def _own_target(project, rule, start, due, **on):
    """Someone's own target for a step that's yours, when the contract sets no date for it."""
    target = None if due else contract_dates.target_for(project, rule, start)
    return {"target": target, "target_why": why_date.of_target(project, rule, start, target, **on) if target else None}


def _open(issue, rule):
    return issue.deadlines.filter(contract_rule=rule, status=Deadline.Status.OPEN).exclude(due_date=None).order_by("due_date").first()


def _notice_steps(issue, user):
    event, stage = issue.event, issues.stage(issue)
    base = {"issue_id": str(issue.pk), "user": user}
    sent = f"Your notice went out on {day(issue.notice.sent_on)}. " if issue.notice else ""
    if stage == "notice":
        due = _open(issue, "notice")
        late = due is not None and due.due_date < timezone.localdate()
        text = ("The time for giving notice has passed, which can cost you the claim. Send it now, say why it's late, and get advice."
                if late else "It protects your right to more time or money. You don't have to claim later.")
        yield item(f"{issue.pk}-notice", "write", "Send a notice", text, subject="Notice", deadline=due, document="notice", **_own_target(event.project, "notice", issue.aware_on, due, issue=issue), progress=document(event, user, "notice"),
                   decline={"label": "Not needed", "action": "settle", "body": {"outcome": "no_claim_needed"}}, **base)
    elif stage == "want_claim":
        due = _open(issue, "detailed_claim")
        until = f"A full claim would be due by {day(due.due_date)}." if due else ""
        yield item(f"{issue.pk}-want", "want_claim", "Do you want to claim?", sent + until, **base)
    elif stage == "detailed_claim":
        due = _open(issue, "detailed_claim")
        until = f"You have until {day(due.due_date)} to send the full claim." if due else "The full claim comes next."
        yield item(f"{issue.pk}-claim", "write", "Send the fully detailed claim", sent + until, subject="Fully detailed claim", deadline=due,
                   **_own_target(event.project, "detailed_claim", issue.aware_on, due, issue=issue),
                   document="claim", progress=document(event, user, "claim"),
                   decline={"label": "Not needed", "action": "claim", "body": {"wants_claim": False}}, **base)
    elif stage == "interim":
        due, last = _open(issue, "interim_claims"), issue.last_interim or issue.detailed_claim
        yield item(f"{issue.pk}-interim", "write", "Keep the claim up to date", "The effects continue, so interim claims follow until they end.",
                   subject="Next interim claim", deadline=due, document="claim", **_own_target(event.project, "interim_claims", last.sent_on, due, issue=issue),
                   progress=document(event, user, "claim"), can_end_effects=True, **base)
    elif stage == "final_claim":
        due = _open(issue, "final_claim")
        yield item(f"{issue.pk}-final", "write", "Send the final claim", f"The effects ended on {day(issues.effects_ended(issue))}.",
                   subject="Final claim", deadline=due, document="claim", **_own_target(event.project, "final_claim", issues.effects_ended(issue), due, issue=issue), progress=document(event, user, "claim"),
                   decline={"label": "Not needed", "action": "settle", "body": {"outcome": "dropped"}}, **base)
    elif stage == "reply" and disputes.stage(issue) is None:
        due = _open(issue, "engineer_reply")
        claim = issue.final_claim or issue.detailed_claim
        chase = _chase(claim, "engineer_reply", claim.received_on or claim.sent_on, user, due.due_date if due else None, issue=issue)
        yield item(f"{issue.pk}-reply", "outcome", "Follow up on your claim?" if chase["reminded"] else "Waiting for the Engineer's reply",
                   f"Your claim went out {ago(claim.sent_on)}.", subject="The Engineer's reply", deadline=due, holder="engineer",
                   **chase, **base)
    from tracking import dispute_next  # It builds on this module.

    yield from dispute_next.steps(issue, user)
    if not issue.aware_confirmed and issue.aware_on:
        yield item(f"{issue.pk}-aware", "aware", f"Did you become aware on {day(issue.aware_on)}?",
                   f"{aware_words(event, issue.aware_on) or 'That is the date of the first record here.'} Your due dates count from it.", aware_on=issue.aware_on, **base)


def _question_steps(issue, user):
    base = {"issue_id": str(issue.pk), "user": user}
    if issue.rfi is None:
        yield item(f"{issue.pk}-rfi", "write", "Send your RFI", "Ask the Engineer what's unclear or missing.", document="rfi",
                   progress=document(issue.event, user, "rfi"),
                   decline={"label": "Not needed", "action": "settle", "body": {"outcome": "dropped"}}, **base)
        return
    due, rfi = _open(issue, "rfi_reply"), issue.rfi
    chase = _chase(rfi, "rfi_reply", rfi.received_on or rfi.sent_on, user, due.due_date if due else None, issue=issue)
    yield item(f"{issue.pk}-answer", "answer", "Follow up on your RFI?" if chase["reminded"] else "Waiting for an answer",
               f"“{rfi.title}” went out {ago(rfi.sent_on)}.", subject="The answer to your RFI", deadline=due, holder="engineer", **chase, **base)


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
    if entry.get("reminded"):
        return 0, today  # Someone chose this day for it, so it isn't left behind other questions.
    if entry["kind"] in ("aware", "contract_date"):
        return 3, today
    return (2 if due else 1), due or today


def _agreed(issue):
    """What a claim ended with, and which month's IPA asked for the money."""
    if issue.outcome not in (Issue.Outcome.CLAIM_AGREED, *DISPUTE_OUTCOMES):
        return {}
    return {"agreed": {"days": issue.agreed_days, "amount": issue.agreed_amount, "words": issues.agreed_words(issue, issue.project.currency),
                       "asked_for_in": payment_ref(issue.asked_for_in) if issue.asked_for_in else None}}


def _finished(event, variation, found, open_issues):
    """Whether closing is worth suggesting. A variation is finished once its answer is dealt with and any money is asked for."""
    if open_issues or event.status != "open":
        return False
    if variation:
        return variations.stage(variation) == "finish" and not variations.order_awaited(variation)
    # Something that ended without a claim is finished too, such as a road that opened before it cost you anything.
    return bool(found) or milestones.current(event, "effects_ended") is not None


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
    # "Did the Engineer reject this claim?" answers "Waiting for the Engineer's reply" too.
    rejected = {s["issue_id"] for s in cards if s["type"] == T.CLAIM_REJECTED}
    # "Is this now in dispute?" answers "What now?".
    disputed = {s["issue_id"] for s in cards if s["type"] == T.IN_DISPUTE}
    steps = [s for s in steps if not (s["kind"] in ("rejected", "outcome") and s["issue_id"] in disputed)]
    steps = [s for s in steps if not (s["kind"] == "outcome" and s["issue_id"] in rejected)]
    variation = variations.of(event)
    if variation is not None:
        from tracking import variation_next  # It builds on this module.

        # A question about an email replaces the step it answers, and "What now?" also asks whether to claim.
        answered = {variation_next.ANSWERS.get(c["type"]) for c in cards}
        if "reply" in answered:
            answered |= {"accepted", "order"}  # An email that answers one answers the others.
        own = [{**s, "short": None} for s in variation_next.steps(variation, user) if s["kind"] not in answered]
        if any(s["kind"] in ("difference", "not_variation", "cancelled") for s in own):
            steps = [s for s in steps if s["kind"] != "want_claim"]
        if T.VARIATION_ANSWERED in {c["type"] for c in cards}:
            own = [s for s in own if s["kind"] not in ("difference", "not_variation", "cancelled")]  # They may have changed their answer.
        steps += own
    from tracking import event_next  # It builds on this module too.

    # A suggestion quotes the email that calls for it, so it shows in place of the plain step.
    suggested = {c["type"] for c in cards}
    early = [{**s, "short": None} for s in event_next.steps(event, user)]
    if variation is None and T.NOTICE_NEEDED in suggested:
        early = [s for s in early if s["kind"] != "protect"]
    if T.RFI_NEEDED in suggested:
        early = [s for s in early if s["kind"] != "first"]
    steps += [s for s in early if not (s["kind"] in ("protect", "first") and s["document"] in says_sent)]
    for link in event.item_links.filter(unlinked_at__isnull=True, item__looked_at=None).exclude(item__held_for="").filter(link_shared()).select_related("item"):
        steps.append(item(f"{link.item_id}-held", "held", f"Read “{link.item.title}” yourself first", f"It seems to be written to an AI: “{link.item.held_for}”. Threadline's AI won't read it until you say it's fine.",
                          item_id=str(link.item_id), link=f"/events/{event.pk}?item={link.item_id}"))
    unread = ai_problems.waiting(event)
    if unread is not None:
        steps.append(item(f"{unread.pk}-unread", "ai_failed", "The AI couldn't read this event's emails", "Nothing was suggested from them, so something may be missing. Try again, or read them yourself."))
    asked = {s.get("document") for s in steps if s["kind"] != "first"}
    # Once a notice or RFI is under way, the card that suggested it has done its job.
    cards = [c for c in cards if not (c["type"] in ("notice_needed", "late_answer_notice") and "notice" in asked)]
    entries = [
        item(c["id"], "card", c["title"], c["reason"], due=c["due_date"], card=c) for c in cards
    ] + steps + list(_loose_due_dates(event, user, asked | ({"claim"} if any(s["kind"] == "want_claim" for s in steps) else set())))
    rule = next((r for r in (issues.rule_needed(i) for i in open_issues) if r), None)
    if rule and not any(s["kind"] == "contract_date" and s["rule"] == rule for s in steps):
        entries.append(item(f"rule-{rule}", "contract_date", "", rule=rule))
    if can_manage(user, event.project) and looks_like_payment(event) and not blocker(event):
        likely = likely_payment(event)
        entries.append(item("payment", "is_payment", "Is this a payment, not an event?",
                            "Each month's payment has its own page, with its amounts and due dates. Its emails would move there with it.",
                            choices=[{"id": str(p.pk), "month": f"{p.month:%B %Y}"} for p in Payment.objects.filter(project=event.project).order_by("-month")],
                            payment_id=str(likely.pk) if likely else None))
    if can_manage(user, event.project) and looks_like_variation(event):
        entries.append(item("variation", "is_variation", "Is this a change to the work?",
                            "As a variation, Threadline also follows its price, the Engineer's answer and when it's paid. Nothing already here is lost."))
    if _finished(event, variation, found, open_issues) and not cards and not early:
        entries.append(item("close", "close", "Close this event?", "There's nothing left to do here." if variation else "Everything here is settled." if found else "Its effects have ended, and nothing is open."))
    return {
        "items": sorted(entries, key=order),
        "settled": [{"issue_id": str(i.pk), "label": i.get_outcome_display(), "on": i.settled_on, "kind": i.kind, **_agreed(i)} for i in found if i.settled],
    }


# Payments ----------------------------------------------------------------------------------------------------------

def _month(payment):
    this_year = payment.month.year == timezone.localdate().year
    return f"{payment.month:%B}" if this_year else f"{payment.month:%B %Y}"


def _money(payment, amount):
    whole = amount == amount.to_integral_value()
    return f"{payment.project.currency} {amount:,.0f}" if whole else f"{payment.project.currency} {amount:,.2f}"


def _listed(words):
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def _remember(payment):
    """What belongs in this IPA, and what doesn't, each linked to where its amount is recorded. Nothing is added up."""
    if payments.next_to_send(payment.project) != payment:
        return []  # Everything still to ask for goes in the first IPA to be sent.
    line = lambda text, *months: {"text": text, "payments": [payment_ref(p) for p in months]}  # noqa: E731
    found = [line(f"Include the {_money(payment, left.amount)} left out of {_month(left.payment)}'s IPC, which you chose to ask for again.", left.payment) for left in payments.left_out(payment)]
    found += [line(f"Include {_month(p)}'s work again, as the Engineer hasn't certified it.", p) for p in payments.not_certified(payment)]
    owed = payments.still_owed(payment)
    if owed:
        listed = _listed([f"{_money(payment, late)} for {_month(p)}" for p, late in owed])
        found.append(line(f"Leave out the overdue {listed}. {'It is' if len(owed) == 1 else 'They are'} already certified, so ask the Employer instead.", *(p for p, _ in owed)))
    return found


def _payment_steps(payment, user):
    """The step this payment is at. subject is for its own page; short names the month too, for lists of several."""
    stage, due, today, month = payments.stage(payment), payments.due_dates(payment), timezone.localdate(), _month(payment)
    base = {"payment": payment_ref(payment)}
    late = lambda day: day is not None and day < today  # noqa: E731
    sent = payments.invoice(payment) or payments.statement(payment)
    if stage == "statement_due":
        # With no deadline in the contract, it's simply ready once the month's work is done.
        ends = payments.month_end(payment.month)
        early = due["statement"] is None and today <= ends
        text = f"It covers the work done up to the end of {month}{f', so it can go once the month ends on {day(ends)}' if early else ''}."
        yield item(f"{payment.pk}-statement", "statement", "Send the IPA", text, subject="IPA", short=f"{month} IPA", remember=_remember(payment),
                   due=due["statement"], waiting=early, why=why_date.of_payment(payment, "monthly_statement"),
                   **_own_target(payment.project, "monthly_statement", payments.start_of(payment, "monthly_statement"), due["statement"], payment=payment), **base)
        for issue in payments.agreed_to_ask_for(payment):
            yield item(f"{issue.pk}-agreed", "agreed", f"Include the {_money(payment, issue.agreed_amount)} agreed for “{issue.event.title}”",
                       f"{'You won this when the dispute ended' if issue.outcome in DISPUTE_OUTCOMES else 'The Engineer agreed this claim'}. It's only paid once you ask for it in an IPA.",
                       short=f"{month} IPA: include {_money(payment, issue.agreed_amount)}", issue_id=str(issue.pk), event_id=str(issue.event_id), **base)
        for variation in variations.to_ask_for(payment):
            before = _listed([_month(earlier) for earlier in variations.parts(variation)]) if variations.parts(variation) else ""
            yield item(f"{variation.pk}-variation", "variation",
                       f"Include more of the {_money(payment, variation.agreed_amount)} agreed for “{variation.title}”?" if before else f"Include the {_money(payment, variation.agreed_amount)} agreed for “{variation.title}”?",
                       f"Part of it was in the {before} IPA. If more of the work was done in {month}, ask for it in this IPA." if before else
                       f"The Engineer agreed this variation{f' in {variation.order_number}' if variation.order_number else ''}. If you did the work in {month}, ask for the money in this IPA. If only some of it is done, ask for that part.",
                       short=f"{month} IPA: include {_money(payment, variation.agreed_amount)}", variation={"id": str(variation.pk), "event_id": str(variation.event_id), "title": variation.title, "part_before": bool(before)}, **base)
        unasked = payments.interest_to_ask_for(payment)
        if unasked:
            yield item(f"{payment.pk}-interest", "interest", "Ask for interest on what was paid late?",
                       f"Your contract allows it, and {_listed([_month(p) for p in unasked])} {'was' if len(unasked) == 1 else 'were'} late. Work it out from the days it was late, and put it in this IPA.",
                       short=f"{month} IPA: include interest?", late_ids=[str(p.pk) for p in unasked], clause=payments.interest_clause(payment.project), **base)
    elif stage == "waiting_ipc":
        asked = f"You asked for {_money(payment, payment.asked_amount)}. " if payment.asked_amount else ""
        text = f"{asked}Your IPA went out {ago(sent.sent_on)}, and the Engineer hasn't certified it yet."
        if late(due["ipc"]):
            text += " Your next IPA covers this work too."
        chase = _chase(sent, "ipc", sent.received_on or sent.sent_on, user, due["ipc"], payment=payment)
        yield item(f"{payment.pk}-ipc", "ipc", "Follow up on the IPC?" if chase["reminded"] else "Waiting for the Engineer's IPC", text,
                   subject="The Engineer's IPC", short=f"{month} IPC{': follow up?' if chase['reminded'] else ''}",
                   due=due["ipc"], holder="engineer", why=why_date.of_payment(payment, "ipc"), can_claim=late(due["ipc"]) and payments.claim_event(payment) is None, **chase, **base)
    else:
        if stage == "tax_invoice":
            by = f" The money is due by {day(due['payment'])}." if due["payment"] and not late(due["payment"]) else ""
            yield item(f"{payment.pk}-invoice", "invoice", "Send the tax invoice", f"No invoice is on file yet, and that could hold up payment.{by}",
                       short=f"{month} needs a tax invoice", why=why_date.of_payment(payment, "payment"), **base)
        if stage != "paid" and payment.certified_amount is not None:
            got = payments.received(payment)
            left = payments.owed(payment) - got
            if left <= 0:
                yield item(f"{payment.pk}-close", "paid", f"Is {month} fully paid?", f"All {_money(payment, payments.owed(payment))} has arrived.", **base)
            elif stage == "waiting_payment" or late(due["payment"]) or got:
                text = f"{_money(payment, got)} has arrived. {_money(payment, left)} is still to come." if got else (
                    f"{payments.owed_words(payment, _money)}The Employer had until {day(due['payment'])} to pay." if late(due["payment"])
                    else f"{payments.owed_words(payment, _money)}The Employer has until {day(due['payment'])} to pay." if due["payment"]
                    else "The Employer hasn't paid yet.")
                if sent and not due["payment"]:
                    text += f" Your {'tax invoice' if sent.kind == 'invoice' else 'IPA'} went out {ago(sent.sent_on)}."
                chase = _chase(sent, "payment", payments.start_of(payment, "payment"), user, due["payment"], payment=payment)
                yield item(f"{payment.pk}-money", "money", f"Follow up on {_money(payment, left)}?" if chase["reminded"] else f"Waiting for {_money(payment, left)}", text,
                           subject=_money(payment, left), short=f"{month} payment{': follow up?' if chase['reminded'] else ''}",
                           due=due["payment"], holder="employer", why=_overdue_why(payment, late(due["payment"])), can_claim=late(due["payment"]) and payments.claim_event(payment) is None, **chase, **base)
    short_by = payments.unexplained(payment)
    if short_by:
        yield item(f"{payment.pk}-short", "unexplained", f"Why wasn't {_money(payment, short_by)} certified?",
                   f"You asked for {_money(payment, payment.asked_amount)} and {_money(payment, payment.certified_amount)} was certified. The IPC says what was left out.",
                   short=f"{month}: {_money(payment, short_by)} not explained", **base)
    for line in payments.undecided(payment):
        yield item(f"{line.pk}", "refused", f"What do you want to do about the {_money(payment, line.amount)} refused?",
                   "The Engineer left it out of the IPC. Ask why, and add it to your next IPA with better proof. If they keep refusing, you can claim it.", short=f"{month}: {_money(payment, line.amount)} refused", line_id=str(line.pk),
                   ask_why={"item_id": _own_email(payments.statement(payment), user), "text": f"We refer to the IPC for {payment.month:%B %Y}. {_money(payment, line.amount)} of our application was left out.\n\nPlease tell us why, and what you need from us to certify it."}, **base)


def _overdue_why(payment, late):
    """Behind the date the money is due. Once it's late, it also says why it isn't asked for in another IPA."""
    found = why_date.of_payment(payment, "payment")
    if found and late:
        found["note"] = "This money is already certified, so the Employer owes it now. Don't add it to another IPA."
    return found


# What saying the problem is fixed does, so the button needs no explaining.
IF_FIXED = "If they pay or deal with the problem first, say so here. That closes the notice and stops the countdown, and records no money."
STILL_OPEN = "If they fix the problem later, say so here and this notice closes."


def _warning_steps(payment, user):
    """A notice of suspension or termination someone has started here. Threadline never suggests one."""
    for issue in payment.file.issues.filter(kind__in=issues.WARNING_RULES, outcome="").order_by("created_at"):
        stage, name = issues.stage(issue), issue.get_kind_display()
        base = {"issue_id": str(issue.pk), "payment": payment_ref(payment), "short": f"{_month(payment)}: {name.lower()}"}
        if stage == "write":
            progress = document(payment.file, user, issue.kind)
            if progress["state"] == "new":
                continue  # A colleague's draft, or one that was deleted. It isn't suggested to anyone else.
            yield item(f"{issue.pk}-write", "write", f"{name} in your drafts" if progress["state"] == "draft" else f"{name}: not marked as sent", "It hasn't been sent. Legal advice recommended." if progress["state"] == "draft" else "It's finished but not marked as sent. Legal advice recommended.",
                       document=issue.kind, progress=progress,
                       decline={"label": "Not needed", "action": "settle", "body": {"outcome": "dropped"}}, **base)
        elif stage == "countdown":
            ends = issues.countdown_end(issue)
            until = f"Its notice period ends on {day(ends)}." if ends else "Its notice period starts once you record when they received it."
            yield item(f"{issue.pk}-countdown", "fixed", f"{name} sent", f"{until} {IF_FIXED}", due=None, waiting=True, holder="employer", ends_on=ends, **base)
        else:
            text = f"{issues.NOT_FIXED[issue.kind]} {STILL_OPEN}" if stage == "ended" else "The notice period has ended. If they paid or dealt with the problem, this notice closes. No money is recorded."
            yield item(f"{issue.pk}-check", "fixed", f"{name}: did the Employer fix the problem?", text, ended=True, not_fixed=stage == "ended", **base)
        rule = issues.rule_needed(issue)
        if rule:
            yield item(f"rule-{rule}", "contract_date", "", rule=rule, **base)


def payment_ref(payment):
    return {"id": str(payment.pk), "title": f"{_month(payment)} payment", "month": _month(payment)}


# A question about an email answers the step it's about, so only the question shows. Money received may be only part of
# what's owed, so late payment always shows too.
ANSWERS = {T.STATEMENT_SENT: "statement", T.IPC_RECEIVED: "ipc"}


def for_payment(payment, user, cards=None):
    """What one payment needs now, most urgent first."""
    if cards is None:
        cards = [c for c in payment_cards(payment.project, user) if c.payment_id == payment.pk or c.event_id == payment.file_id]
    answered = {ANSWERS.get(c.type) for c in cards}
    entries = [item(str(c.pk), "card", (data := suggestions.card(c, user))["title"], data["reason"], card=data, payment=payment_ref(payment),
                    short=data["title"] if data["form"] else f"{_month(payment)}: {data['title'][0].lower()}{data['title'][1:]}") for c in cards]
    entries += [s for s in _payment_steps(payment, user) if s["kind"] not in answered]
    entries += list(_warning_steps(payment, user))
    entries += [{**e, "payment": payment_ref(payment), "short": e["title"]} for e in _loose_due_dates(payment.file, user, set())]
    return {"items": sorted(entries, key=order), "settled": []}


def payment_cards(project, user):
    """Suggestions about payment emails."""
    return [s for s in suggestions.pending(project, user) if s.payment_id or (s.event_id and s.event.is_payment)]


def for_payments(project, user):
    """The most urgent thing on each payment that isn't just waiting, most urgent payment first."""
    cards = payment_cards(project, user)
    top = []
    for payment in Payment.objects.filter(project=project).select_related("project", "file"):
        mine = [c for c in cards if c.payment_id == payment.pk or c.event_id == payment.file_id]
        found = [e for e in for_payment(payment, user, mine)["items"] if not e["waiting"]]
        if found:
            top.append({**found[0], "more": len(found) - 1})
    return sorted(top, key=order)
