"""Practice claims the Engineer turned down. The events, amounts and replies are made up for practice."""
from datetime import timedelta

from django.utils import timezone

from records import services
from records.models import AISuggestion
from tracking import disputes, issues, milestones, suggestions
from tracking.models import DisputeRoute, Issue, SentRecord

# How the practice contract settles a dispute: its Particular Conditions delete the standard dispute board.
DISPUTES = ("cannot be settled amicably within thirty (30) days of a Party's written notice of dispute, shall be referred to and finally resolved by "
            "arbitration administered by the Dubai International Arbitration Centre (DIAC)")
REJECTION = "We reject your claim for an extension of time of 5 days, as the road closure was announced before the Base Date."


def _claimed(user, project, title, description, sent_days_ago, **cause):
    """An event whose claim has gone out and whose effects have ended, so the Engineer's reply is next."""
    today = timezone.localdate()
    ago = lambda days: today - timedelta(days=sent_days_ago + days)  # noqa: E731
    event = services.create_event(user, project, title=title, description=description, **cause)
    services.file_item(user, services.create_manual_item(user, project, f"Site diary: {title.split(',')[0].lower()}", description, ago(40)), [event])
    issue = Issue.objects.create(project=project, event=event, kind=Issue.Kind.NOTICE, started_by=user, wants_claim=True, aware_on=ago(40), aware_confirmed=True)
    for field, kind, name, days in (("notice", SentRecord.Kind.NOTICE, "Notice", 32), ("detailed_claim", SentRecord.Kind.CLAIM, "Detailed claim", 0)):
        setattr(issue, field, SentRecord.objects.create(project=project, event=event, kind=kind, title=f"{name}: {title.split(',')[0].lower()}", sent_on=ago(days), marked_by=user))
    issue.save()
    milestones.add(user, event, "effects_ended", ago(20))
    issues.ensure_due_dates(issue, user)
    return issue


def seed(user, project, clause):
    today = timezone.localdate()
    # Read from the contract, and not accepted yet, so it's asked about where it's first needed.
    DisputeRoute.objects.update_or_create(project=project, defaults={"suggested": {
        "steps": ["notice", "talks", "final"], "decider": "", "final": "arbitration", **clause(project, DISPUTES),
        "reason": "Your Particular Conditions delete the dispute board and go from talks to arbitration.",
    }})
    # The Engineer turned this one down too, and the notice of dispute has gone out.
    crane = _claimed(user, project, "Crane exclusion zone near the school, in dispute (practice)", "The Employer stopped the crane from working over the school side.", 75, type="other", type_name="Working limits")
    disputes.start(user, crane, today - timedelta(days=33))
    disputes.record(user, crane, "raised", today - timedelta(days=12))

    # The Engineer's reply is in the records, and a person has to say it's a rejection.
    road = _claimed(user, project, "Road closed for utility works, claim rejected (practice)", "The municipality closed the access road for utility works.", 30, type="access_delay")
    reply = services.create_manual_item(user, project, "Engineer's response to your road closure claim", REJECTION, today - timedelta(days=2))
    services.file_item(user, reply, [road.event])
    suggestions.propose(road.event, AISuggestion.Type.CLAIM_REJECTED, issue=road, sources=[{"item_id": str(reply.pk), "quote": REJECTION}],
                        ai_values={"rejected_on": reply.occurred_at.date().isoformat()}, reason="It arrived after your claim went out, and says it's turned down.")
