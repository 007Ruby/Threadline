"""What a dispute goes through under this project's contract: who decides, whether there are talks, and what's final.

It's read from the contract with a word-for-word quote, then accepted or changed by a person. Many contracts change the
standard form here, such as deleting the dispute board, so a gap is never filled with a standard step.
"""
import re

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from audit.services import record_audit
from contracts.models import ContractChunk
from projects.access import can_manage
from records.quotes import quote_in
from tracking.models import DisputeRoute

Step, Decider, Final = DisputeRoute.Step, DisputeRoute.Decider, DisputeRoute.Final
SEARCH = "dispute notice of dispute dispute board adjudication amicable settlement arbitration courts"
FIELDS = ("steps", "decider", "final")
# A step is only believed when the clause it's read from speaks of it.
EVIDENCE = {
    Step.NOTICE: r"\bnotice", Step.TALKS: r"amicabl|settle|negotiat|mediat|conciliat",
    Decider.BOARD: r"\bboard\b|\bDAA?B\b", Decider.ADJUDICATOR: r"adjudicat", Decider.ENGINEER: r"\bEngineer", Decider.OTHER: r"decision|determin|decide",
    Final.ARBITRATION: r"arbitra", Final.COURT: r"\bcourts?\b",
}
DECIDER_WORDS = {Decider.BOARD: "the dispute board", Decider.ADJUDICATOR: "the adjudicator", Decider.ENGINEER: "the Engineer", Decider.OTHER: "whoever your contract names", "": "whoever your contract names"}
FINAL_WORDS = {Final.ARBITRATION: "arbitration", Final.COURT: "court", "": "a final decision"}


def get(project):
    return DisputeRoute.objects.filter(project=project).select_related("confirmed_by").first()


def confirmed(project):
    """The route in force, or None while nobody has accepted one."""
    found = get(project)
    return found if found and found.confirmed else None


def _values(steps, decider, final):
    return {"steps": steps, "decider": decider if Step.DECISION in steps else "", "final": final if Step.FINAL in steps else ""}


def read(proposal, clause_keys):
    """The AI's reading once checked, or None. A step its own clause doesn't speak of is dropped."""
    passage, quote = clause_keys.get(proposal.get("clause")), str(proposal.get("quote") or "").strip()
    wanted, decider, final = proposal.get("steps"), proposal.get("decider"), proposal.get("final")
    if passage is None or not isinstance(wanted, list) or not quote_in(passage.text, quote):
        return None
    says = lambda key: key in EVIDENCE and re.search(EVIDENCE[key], passage.text, re.I) is not None  # noqa: E731
    supported = {Step.NOTICE: says(Step.NOTICE), Step.TALKS: says(Step.TALKS), Step.DECISION: decider in Decider.values and says(decider),
                 Step.FINAL: final in Final.values and says(final)}
    steps = [step for step in dict.fromkeys(str(entry) for entry in wanted) if supported.get(step)]
    if not steps:
        return None
    return {**_values(steps, decider, final), "chunk_id": str(passage.chunk_id), "label": f"{passage.part}, {passage.heading}"[:300], "quote": quote,
            "reason": str(proposal.get("reason") or "")[:300]}


def _differs(route, values):
    return any(getattr(route, field) != values.get(field, "") for field in FIELDS)


def suggest(project, proposal, clause_keys):
    """Keep the AI's reading for a person to check. One already accepted only gains a suggested change."""
    values = read(proposal, clause_keys) if proposal else None
    if values is None:
        return None
    route, _ = DisputeRoute.objects.get_or_create(project=project)
    route.suggested = values if not route.confirmed or _differs(route, values) else {}
    route.save()
    record_audit(None, "dispute_route.suggested", route, company=project.company, suggested=values)
    return route


def _confirm(actor, route, values, *, by_hand):
    before = {field: getattr(route, field) for field in FIELDS} if route.confirmed else None
    for field in FIELDS:
        setattr(route, field, values[field])
    route.confirmed_by, route.confirmed_at, route.entered_by_hand = actor, timezone.now(), by_hand
    route.save()
    record_audit(actor, "dispute_route.confirmed", route, company=route.project.company, before=before, after=values, by_hand=by_hand)
    return route


@transaction.atomic
def agree(actor, project):
    """Accept the AI's reading. Anyone may the first time; changing one already accepted needs a manager."""
    route = get(project)
    if route is None or not route.suggested:
        raise ValidationError({"detail": "There's nothing to agree to yet. Enter the steps by hand."})
    if route.confirmed and not can_manage(actor, project):
        raise PermissionDenied("Only a project manager can change this. Ask a manager.")
    found, route.suggested = route.suggested, {}
    chunk = found.get("chunk_id")
    route.source_chunk_id = chunk if chunk and ContractChunk.objects.filter(pk=chunk).exists() else None
    route.source_label, route.source_quote = found.get("label", ""), found.get("quote", "")
    return _confirm(actor, route, {field: found[field] for field in FIELDS}, by_hand=False)


@transaction.atomic
def edit(actor, project, steps, decider="", final=""):
    """A manager says what the contract sets. The clause stays beside it, to check against."""
    if not can_manage(actor, project):
        raise PermissionDenied("Only a project manager can change this. Ask a manager.")
    if not isinstance(steps, list) or not steps or len(set(steps)) != len(steps) or any(step not in Step.values for step in steps):
        raise ValidationError({"steps": "Choose at least one step."})
    if Step.FINAL in steps and steps[-1] != Step.FINAL:
        raise ValidationError({"steps": "The final decision comes last."})
    if (decider and decider not in Decider.values) or (final and final not in Final.values):
        raise ValidationError({"detail": "Choose from the list."})
    route, _ = DisputeRoute.objects.get_or_create(project=project)
    values = _values(steps, decider or "", final or "")
    if route.suggested and not any(values[field] != route.suggested.get(field) for field in FIELDS):
        return agree(actor, project)  # Exactly what the contract was read to say.
    return _confirm(actor, route, values, by_hand=True)


def labels(values):
    """The steps in order, in words: "A written notice of dispute", then "Talks to settle it", then "Arbitration"."""
    named = {Step.DECISION: Decider(values["decider"]).label + " decides it" if values["decider"] else Step.DECISION.label,
             Step.FINAL: Final(values["final"]).label if values["final"] else Step.FINAL.label}
    return [str(named.get(step, Step(step).label)) for step in values["steps"]]


def clause(route):
    """Where it comes from, or None. For steps typed by hand, the clause the AI read is there to compare."""
    if route is None:
        return None
    if route.source_quote:
        return {"chunk_id": str(route.source_chunk_id) if route.source_chunk_id else None, "label": route.source_label, "quote": route.source_quote}
    read_from = route.suggested if route.suggested.get("quote") else None
    return {"chunk_id": read_from["chunk_id"], "label": read_from["label"], "quote": read_from["quote"]} if read_from else None


def data(project, user):
    route = get(project)
    found = route.suggested if route else {}
    person = route.confirmed_by if route else None
    values = {field: getattr(route, field) for field in FIELDS} if route and route.confirmed else None
    return {
        "status": "empty" if not route or not (route.confirmed or found) else "to_check" if not route.confirmed else "change_suggested" if found else "confirmed",
        "route": {**values, "labels": labels(values)} if values else None, "clause": clause(route), "entered_by_hand": bool(route and route.entered_by_hand),
        "confirmed_by": (person.display_name or person.username) if person else None, "can_edit": can_manage(user, project),
        "suggested": {**{field: found[field] for field in FIELDS}, "labels": labels(found), "reason": found.get("reason", ""),
                      "clause": {key: found[key] for key in ("chunk_id", "label", "quote")}} if found else None,
    }
