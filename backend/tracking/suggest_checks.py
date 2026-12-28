"""Whether a card the AI proposes fits where the event really is. One that doesn't is dropped, never shown.

The AI reads the emails; this reads what's recorded. So "the Engineer answered" needs a variation still waiting for that
answer, and "this is your claim" needs an email you sent, on a claim that hasn't gone out yet.
"""
from records.models import AISuggestion, EmailDetail
from tracking import disputes, issues, variations
from tracking.models import DISPUTE_OUTCOMES, Issue, SentRecord

T = AISuggestion.Type
Doc = SentRecord.Kind
# What the AI may say an email you sent is. Never a notice of suspension or termination.
SENT_AS = (Doc.NOTICE, Doc.CLAIM, Doc.INTERIM_CLAIM, Doc.FINAL_CLAIM, Doc.RFI, Doc.PRICE, Doc.CONFIRMATION)
ANSWERS = (*variations.Answer.values, variations.DISCUSSING, variations.SOMETHING_ELSE, variations.PROPOSAL, variations.REVISE, variations.ORDER)
OUTCOMES = (Issue.Outcome.CLAIM_AGREED, Issue.Outcome.NO_CLAIM_NEEDED, Issue.Outcome.DROPPED, *DISPUTE_OUTCOMES)


def _from_you(item):
    email = getattr(item, "email", None)
    return email is None or email.direction == EmailDetail.Direction.SENT


def _to_you(item):
    email = getattr(item, "email", None)
    return email is None or email.direction == EmailDetail.Direction.RECEIVED


def _claims(event):
    return list(event.issues.filter(kind=Issue.Kind.NOTICE, outcome="").select_related("event", "project", "notice", "detailed_claim", "final_claim"))


def _can_be_sent(event, document):
    """Whether a document of this kind is what the event is waiting to send."""
    variation, claims = variations.of(event), _claims(event)
    stages = {issues.stage(issue) for issue in claims}
    if document == Doc.NOTICE:
        return not any(issue.notice_id for issue in claims)
    if document == Doc.CLAIM:
        return bool(stages & {"want_claim", "detailed_claim"})
    if document == Doc.INTERIM_CLAIM:
        return "interim" in stages
    if document == Doc.FINAL_CLAIM:
        return bool(stages & {"interim", "final_claim"})
    if document == Doc.CONFIRMATION:
        return variation is not None and not variation.in_writing and variations.confirmation(variation) is None
    return document == Doc.RFI


def _sent(event, item, proposal):
    document = proposal.get("document")
    if document not in SENT_AS or not _from_you(item) or SentRecord.objects.filter(item=item).exists():
        return None
    if document == Doc.PRICE:
        # A price has its own card, with the amount and the days to check.
        return {"type": T.VARIATION_PRICED} if price_fits(event, item) else None
    if not _can_be_sent(event, document):
        return None
    return {"payload": {"kind": document}, "key": f"{document}-{item.pk}", "ai_values": {"sent_on": item.occurred_at.date().isoformat()}}


def price_fits(event, item):
    """A first price, or a new one sent after an answer you didn't accept."""
    variation = variations.of(event)
    if variation is None or variation.answer == variations.Answer.AGREED:
        return False
    if variations.price(variation) is None:
        return not variation.answer
    if variation.changes_asked_on:
        return item.occurred_at.date() >= variation.changes_asked_on
    since = variation.answered_on or variations.discussed(variation)
    return since is not None and item.occurred_at.date() > since


def answer_fits(event, item, answer=""):
    """The first answer, or a later email that changes the one recorded."""
    variation = variations.of(event)
    if variation is None or not _to_you(item):
        return False
    if answer == variations.ORDER:
        return variation.ordered_on is None
    if answer == variations.PROPOSAL and (variation.proposal_asked_on or variation.ordered_on):
        return False  # Already recorded, or already ordered.
    if answer == variations.REVISE and (variations.price(variation) is None or variation.changes_asked_on or variation.ordered_on):
        return False  # There's no proposal to change, or they've already asked.
    if not variation.answer:
        return True
    return variation.answered_on is not None and item.occurred_at.date() > variation.answered_on and answer != variation.answer


def _answered(event, item, proposal):
    answer = proposal.get("answer") if proposal.get("answer") in ANSWERS else ""  # Empty when none clearly fits.
    return {"ai_values": {"answer": answer}} if answer_fits(event, item, answer) else None


def _in_writing(event, item, proposal):
    variation = variations.of(event)
    return {} if variation is not None and not variation.in_writing and not variation.answer and _to_you(item) else None


def _claim_sent(issue):
    return issue is not None and issue.kind == Issue.Kind.NOTICE and bool(issue.detailed_claim_id or issue.final_claim_id)


def _rejected(event, item, proposal, issue):
    if not _claim_sent(issue) or disputes.dates(issue)["rejected"] or not _to_you(item):
        return None
    return {"ai_values": {"rejected_on": item.occurred_at.date().isoformat()}}


def _details(event, item, proposal, issue):
    # Each request is its own card: answering one doesn't answer the next.
    asked = issue is not None and (issue.notice_id or _claim_sent(issue)) and _to_you(item)
    return {"key": f"details-{item.pk}"} if asked else None


def _in_dispute(event, item, proposal, issue):
    """Either side can say it's in dispute, once the claim has gone out."""
    if not _claim_sent(issue) or disputes.stage(issue) == "in_dispute":
        return None
    on, rejected = item.occurred_at.date(), disputes.dates(issue)["rejected"]
    return None if rejected and on < rejected else {"ai_values": {"disputed_on": on.isoformat()}}


def _settled(event, item, proposal, issue):
    outcome = proposal.get("outcome")
    if issue is None:
        return None
    if outcome in DISPUTE_OUTCOMES and not issue.rejection_disputed:
        return None
    return {"ai_values": {"outcome": outcome}} if outcome in OUTCOMES else {}


def _amendment(event, item, proposal):
    """Each email is its own question, and one already added isn't asked about again."""
    return None if event.amendments.filter(versions__processing_status="ready", signed_on__gte=item.occurred_at.date()).exists() else {"key": f"amendment-{item.pk}"}


ON_THE_EVENT = {T.MARK_SENT: _sent, T.VARIATION_ANSWERED: _answered, T.IN_WRITING: _in_writing, T.AMENDMENT: _amendment}
ON_A_CLAIM = {T.CLAIM_REJECTED: _rejected, T.DETAILS_ASKED: _details, T.IN_DISPUTE: _in_dispute, T.SETTLED_CHECK: _settled}
NEEDS_ISSUE = (*ON_A_CLAIM, T.RFI_ANSWERED)


def fit(type, event, item, proposal, issue=None):
    """What to add to the card, or None when it doesn't fit. A type with nothing to check adds nothing."""
    if type in ON_THE_EVENT:
        return ON_THE_EVENT[type](event, item, proposal)
    if type in ON_A_CLAIM:
        return ON_A_CLAIM[type](event, item, proposal, issue)
    return {}


def still_fits(suggestion):
    """Whether a card is still worth asking. Someone may have recorded the same thing by hand since."""
    event, type = suggestion.event, suggestion.type
    if type == T.TYPE_CHANGE:
        return event.type != suggestion.payload.get("to")
    if type not in (T.VARIATION_ANSWERED, T.IN_WRITING, T.IN_DISPUTE):
        return True
    variation = variations.of(event)
    if type == T.IN_WRITING:
        return variation is not None and not variation.in_writing
    if type == T.IN_DISPUTE:
        return disputes.stage(suggestion.issue) != "in_dispute" and not suggestion.issue.settled
    latest = suggestion.item
    return variation is not None and (latest is None or answer_fits(event, latest, suggestion.ai_values.get("answer", "")))
