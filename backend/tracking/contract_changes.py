"""What has changed since the contract was signed, and why.

Two groups, because they come from different documents. Variation orders and agreed claims change the work, the price and
the completion date. Only an amendment both sides signed changes the terms. Every row is worked out from what's recorded,
never typed, so taking an order or an answer back takes its row away. The contract's own text is never edited.
"""
import re
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from audit.models import AuditLog
from audit.services import record_audit
from contracts.models import ContractDocument, ContractDocumentVersion
from contracts.search import current_chunks
from projects.access import can_manage
from records.attachments import item_text
from records.models import Event, ItemEventLink
from records.references import find_references
from records.visibility import link_shared
from tracking import payments, variations
from tracking.homes import home_of, record_link
from tracking.models import DISPUTE_OUTCOMES, ContractBasics, ContractDate, Issue, Variation
from tracking.rules import BY_KEY

ZERO = Decimal("0")
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
DAY = rf"(\d{{1,2}}(?:st|nd|rd|th)?\s+(?:{MONTHS})\s+\d{{4}})"
# How a contract usually states them. Only a figure in the same sentence counts.
PRICE = re.compile(r"(?:Contract Price|Contract Sum|(?:Accepted )?Contract Amount)\b[^.;]{0,80}?(?:AED|Dhs?\.?|SAR|QAR|OMR|USD|EUR|GBP)\s*(\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?)", re.I)
COMPLETION = re.compile(rf"(?:Time for Completion|Completion Date|Date for Completion)\b(?:(?!Agreement|dated|signed)[^;]){{0,120}}?{DAY}", re.I)


# The price and completion date you signed -------------------------------------------------------------------------

def _found(project, pattern):
    """(value, quote, chunk) for the first place the contract states it, or None. No AI."""
    chunks = current_chunks(project).exclude(version__document__doc_type=ContractDocument.DocType.AMENDMENT)
    for chunk in chunks.order_by("part__precedence_rank", "part__position", "position"):
        found = pattern.search(" ".join(chunk.text.split()))
        if found:
            return found.group(1), found.group(0), chunk
    return None


def _day(words):
    return datetime.strptime(re.sub(r"(?<=\d)(?:st|nd|rd|th)", "", " ".join(words.split())), "%d %B %Y").date()


def suggested(project):
    """What the contract's own words give, to accept or correct: {"price": …, "completion_on": …}. Each may be missing."""
    result = {}
    for key, pattern, read in (("price", PRICE, lambda s: Decimal(s.replace(",", ""))), ("completion_on", COMPLETION, _day)):
        found = _found(project, pattern)
        if found is None:
            continue
        try:
            value = read(found[0])
        except ValueError:
            continue  # Such as 31 June: a misprint a person has to sort out.
        chunk = found[2]
        result[key] = {"value": value, "clause": {"chunk_id": str(chunk.pk), "label": f"{chunk.part.name if chunk.part else 'Contract'}, {chunk.heading}"[:300], "quote": found[1]}}
    return result


def basics(project):
    return ContractBasics.objects.filter(project=project).select_related("confirmed_by").first()


@transaction.atomic
def set_basics(actor, project, price, completion_on):
    """A manager accepts or corrects the price and completion date in the signed contract. Either can be left empty."""
    if not can_manage(actor, project):
        raise PermissionDenied("Only a project manager can change this. Ask a manager.")
    price = payments._amount(price, "price") if price not in (None, "") else None
    found, _ = ContractBasics.objects.get_or_create(project=project)
    before = {"price": str(found.price), "completion_on": str(found.completion_on)}
    found.price, found.completion_on, found.confirmed_by, found.confirmed_at = price, completion_on, actor, timezone.now()
    found.save()
    record_audit(actor, "contract.basics_set", found, company=project.company, before=before, after={"price": str(price), "completion_on": str(completion_on)})
    return found


# Work, price and time ----------------------------------------------------------------------------------------------

def _record_for(event, on, amount, reference):
    """The shared email behind a change, with the sentence that says so. None when it was recorded by hand."""
    from tracking.reading import _sentences

    links = ItemEventLink.objects.filter(event=event, unlinked_at__isnull=True).filter(link_shared()).select_related("item").order_by("item__occurred_at")
    figure = f"{amount:,.0f}" if amount else None
    # The sentence with the amount says most. Failing that, one that names the order on the day it came.
    says = (lambda item, sentence: bool(figure) and figure in sentence and item.occurred_at.date() >= on,
            lambda item, sentence: bool(reference) and reference in find_references(sentence) and item.occurred_at.date() == on) if on else ()
    for test in says:
        for link in links:
            item = link.item
            for sentence in _sentences(f"{item.title}.\n{item_text(item)}"):
                if test(item, sentence):
                    return {"title": item.title, "date": item.occurred_at.date(), "quote": sentence[:300], "link": record_link(home_of(event), item.pk)}
    return None


def _row(event, kind, label, number, on, amount, days, note=""):
    reference = (find_references(number) or [""])[0] if number else ""
    return {"id": f"{kind}-{event.pk}", "kind": kind, "label": label, "number": number, "title": event.title, "on": on, "amount": amount or None, "days": days or None, "note": note,
            "event": {"id": str(event.pk), "title": event.title, "link": home_of(event)["link"]}, "record": _record_for(event, on, amount, reference)}


def ordered_changes(project):
    """A change counts once something in writing orders it. One that's only agreed in an email waits for its order."""
    found = Variation.objects.filter(project=project, event__type=Event.Type.VARIATION, event__binned_at__isnull=True).select_related("event")
    return [v for v in found if variations.ordered(v) and (v.agreed_amount or v.agreed_days or (v.ordered_on and not v.answer))]


def agreed_claims(project):
    """Claims agreed in full or in part, or won or settled in a dispute."""
    found = Issue.objects.filter(project=project, kind=Issue.Kind.NOTICE, event__binned_at__isnull=True).filter(Q(agreed_amount__gt=0) | Q(agreed_days__gt=0))
    ended = Q(outcome__in=[Issue.Outcome.CLAIM_AGREED, Issue.Outcome.REJECTION_ACCEPTED, *DISPUTE_OUTCOMES])
    part = Q(outcome="", event__milestones__kind="claim_rejected", event__milestones__undone_at__isnull=True)
    return list(found.filter(ended | part).select_related("event").distinct())


def work(project):
    rows = []
    for v in ordered_changes(project):
        waiting = not v.answer
        rows.append(_row(v.event, "variation", "Variation order" if v.ordered_on else "Variation", v.order_number or v.reference, v.ordered_on or v.answered_on, v.agreed_amount, v.agreed_days,
                         "Ordered, but its price isn't agreed yet." if waiting else ""))
    for issue in agreed_claims(project):
        rejected = issue.event.milestones.filter(kind="claim_rejected", undone_at__isnull=True).order_by("-on_date").first()
        on = issue.settled_on or (rejected.on_date if rejected else None)
        rows.append(_row(issue.event, "claim", "Claim", "", on, issue.agreed_amount, issue.agreed_days, "" if issue.settled else "The rest is still open."))
    return sorted(rows, key=lambda row: row["on"] or date.min, reverse=True)


# Terms -------------------------------------------------------------------------------------------------------------

def _period(values):
    if not values or values.get("state") != "period" or not values.get("period_days"):
        return "No fixed time" if values and values.get("state") == "no_fixed_period" else "Not set"
    return f"{values['period_days']} {'working ' if values.get('day_basis') == 'working' else ''}days"


def terms(project):
    """Each signed amendment, with the contract dates it changed or would change."""
    rows = []
    versions = ContractDocumentVersion.objects.filter(document__project=project, document__doc_type=ContractDocument.DocType.AMENDMENT, processing_status="ready")
    for version in versions.select_related("document", "document__event").order_by("-document__signed_on"):
        chunks = {str(pk) for pk in version.chunks.values_list("pk", flat=True)}
        changed = []
        for found in ContractDate.objects.filter(project=project):
            now = {"state": found.state, "period_days": found.period_days, "day_basis": found.day_basis}
            if found.confirmed and str(found.source_chunk_id) in chunks:
                log = AuditLog.objects.filter(action="contract_date.confirmed", entity_id=str(found.pk)).order_by("-created_at").first()
                before = (log.before_after or {}).get("before") if log else None
                changed.append({"rule": found.rule, "label": BY_KEY[found.rule].label, "from": _period(before), "to": _period(now), "status": "confirmed", "quote": found.source_quote})
            elif found.suggested and found.suggested.get("chunk_id") in chunks:
                changed.append({"rule": found.rule, "label": BY_KEY[found.rule].label, "from": _period(now), "to": _period(found.suggested), "status": "suggested", "quote": found.suggested.get("quote", "")})
        event, first = version.document.event, version.chunks.order_by("position").first()
        rows.append({"id": str(version.pk), "title": version.document.title, "on": version.document.signed_on, "dates": changed,
                     "event": {"id": str(event.pk), "title": event.title, "link": home_of(event)["link"]} if event and event.binned_at is None else None,
                     "chunk_id": str(first.pk) if first else None})
    return rows


# Reading -----------------------------------------------------------------------------------------------------------

def data(project, user):
    found, read, rows = basics(project), suggested(project), work(project)
    added, extra = sum((row["amount"] or ZERO for row in rows), ZERO), sum(row["days"] or 0 for row in rows)
    price, ends = (found.price, found.completion_on) if found else (None, None)
    return {
        "price": {"original": price, "change": added, "now": price + added if price is not None else None},
        "completion": {"original": ends, "days": extra, "now": ends + timedelta(days=extra) if ends else None},
        "confirmed": found is not None, "confirmed_by": (found.confirmed_by.display_name or found.confirmed_by.username) if found and found.confirmed_by else None,
        "suggested": read, "work": rows, "terms": terms(project), "can_manage": can_manage(user, project),
    }


def words(project):
    """For the chatbot: where the price and the completion date stand, and each change behind them."""
    found, rows, signed = basics(project), work(project), terms(project)
    if not (found or rows or signed):
        return ""
    money = lambda value: f"{project.currency} {value:,.2f}".removesuffix(".00")  # noqa: E731
    added, extra = sum((row["amount"] or ZERO for row in rows), ZERO), sum(row["days"] or 0 for row in rows)
    lines = []
    if found and found.price is not None:
        lines.append(f"Contract price: {money(found.price)} when signed, {money(found.price + added)} with the changes below.")
    if found and found.completion_on:
        lines.append(f"Completion date: {found.completion_on} when signed, {found.completion_on + timedelta(days=extra)} with the changes below.")
    for row in rows:
        gives = " and ".join(([money(row["amount"])] if row["amount"] else []) + ([f"{row['days']} days"] if row["days"] else [])) or "nothing agreed yet"
        lines.append(f"- {row['label']} {row['number']} on {row['on'] or 'a day not recorded'}, {row['title']}: {gives}. {row['note']}".replace("  ", " ").strip())
    for row in signed:
        lines.append(f"- Amendment signed on {row['on']}, {row['title']}: " + ("; ".join(f"{d['label']} {d['from']} to {d['to']} ({d['status']})" for d in row["dates"]) or "no contract dates changed") + ".")
    return "\n".join(lines)
