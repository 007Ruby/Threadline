"""Publishing a claim or RFI, or sharing a response, with a warning instead of a block.

Before anything is published the server checks four things, every time, whatever the screen sent:

- Private wording: words copied from a record that isn't shared, such as a private email pasted into a comment. The
  warning shows the exact words, their record and who will see them. The author can go back, or publish anyway; an
  override is recorded in the audit history, with the private details shown only to the author.
- Unshared citations: a cited record that isn't shared (any more). Its owner can share it now; otherwise the
  published text keeps the sentence but loses the link, and exports leave the record out.
- Figures with no source, and wording that could cost you (see drafting/checks.py). Both can be published anyway.

Publishing the text never shares a record by itself.
"""
import re

from django.db import transaction

from audit.models import AuditLog
from audit.services import record_audit
from drafting import checks
from drafting.models import Draft, DraftFact, Publication
from drafting.services import changes_since_last_version
from drafting.sources import clause_label
from projects.models import ProjectMembership
from records import services as record_services
from records.attachments import item_text
from records.models import Item
from records.visibility import shared_items, visible_items

MIN_COPIED_WORDS = 8  # Shorter runs are too often ordinary phrases ("in accordance with the contract").
MAX_WARNINGS = 20


class CannotPublish(Exception):
    pass


class NeedsConfirmation(Exception):
    def __init__(self, warnings):
        super().__init__("Publishing needs confirmation.")
        self.warnings = warnings


WORD = re.compile(r"[\w'’%-]+")


def _words(text):
    return WORD.findall(text.lower())


def _copied_runs(sentence, source_words, grams):
    """The longest runs of at least MIN_COPIED_WORDS words in the sentence that appear in the source, as written."""
    spans = [match.span() for match in WORD.finditer(sentence)]
    words = [sentence[a:b].lower() for a, b in spans]
    runs, start = [], 0
    while start <= len(words) - MIN_COPIED_WORDS:
        if tuple(words[start:start + MIN_COPIED_WORDS]) not in grams:
            start += 1
            continue
        end = start + MIN_COPIED_WORDS
        while end < len(words) and f" {' '.join(words[start:end + 1])} " in source_words:
            end += 1
        runs.append(sentence[spans[start][0]:spans[end - 1][1]])  # Exactly as written, punctuation included.
        start = end
    return runs


def _sentences(version):
    return [s for section in version.content.get("sections", []) for s in section["sentences"]]


def audience(draft):
    """Who will see the published text: everyone on the project."""
    members = ProjectMembership.objects.filter(project=draft.project).select_related("user")
    names = sorted({m.user.display_name or m.user.username for m in members} | {draft.project.owner.display_name or draft.project.owner.username})
    return {"label": f"Everyone on {draft.project.name}", "people": names}


def private_wording(draft, actor):
    """Words in the draft copied from records the author can see but the project can't."""
    shared = shared_items(draft.project).values("pk")
    private = visible_items(actor, draft.project).exclude(pk__in=shared).filter(binned_at__isnull=True)
    sentences = _sentences(draft.current())
    found = []
    for item in private.prefetch_related("attachments"):
        tokens = _words(f"{item.title}\n{item_text(item)}")
        source_words = f" {' '.join(tokens)} "  # Padded, so a run only matches whole words.
        grams = {tuple(tokens[i:i + MIN_COPIED_WORDS]) for i in range(len(tokens) - MIN_COPIED_WORDS + 1)}
        if not grams:
            continue
        for sentence in sentences:
            for run in _copied_runs(sentence["text"], source_words, grams):
                found.append({"wording": run, "sentence": sentence["id"], "item_id": str(item.pk), "item_title": item.title})
                if len(found) >= MAX_WARNINGS:
                    return found
    return found


def unshared_citations(draft, actor):
    """Cited records the project can't see. Their owner can share them; otherwise their links are removed."""
    shared = set(shared_items(draft.project).values_list("pk", flat=True))
    used = {key for s in _sentences(draft.current()) for key in s["facts"]}
    facts = draft.facts.filter(key__in=used, source=DraftFact.Source.RECORD, item__isnull=False).select_related("item")
    found = {}
    for fact in facts:
        if fact.item_id not in shared and str(fact.item_id) not in found:
            filed = fact.item.event_links.filter(unlinked_at__isnull=True).exists()
            found[str(fact.item_id)] = {
                "item_id": str(fact.item_id), "item_title": fact.item.title if fact.item.owner_id == actor.pk else "A record you can't share",
                "can_share": fact.item.owner_id == actor.pk and filed and fact.item.binned_at is None,
            }
    return list(found.values())


def check(draft, actor):
    if draft.locked or draft.current() is None:
        raise CannotPublish("Wait until the draft is written.")
    if changes_since_last_version(draft):
        raise CannotPublish("Redraft first, so the published text includes your rejections and comments.")
    if draft.kind == Draft.Kind.RESPONSE:
        item = draft.item
        if item.private or not item.event_links.filter(unlinked_at__isnull=True).exists():
            raise CannotPublish("File and share the email first. A response is shared with the event its email is filed under.")
    return {"private_wording": private_wording(draft, actor), "unshared": unshared_citations(draft, actor), "audience": audience(draft),
            "figures": checks.figures(draft)[:MAX_WARNINGS], "wording": checks.wording(draft)[:MAX_WARNINGS]}


def _snapshot(draft, removed):
    """The version's text and facts, fixed, with links to unshared records removed."""
    version = draft.current()
    facts = {}
    for fact in draft.facts.select_related("item", "chunk", "chunk__part"):
        if fact.rejected or (fact.item_id and str(fact.item_id) in removed):
            continue
        facts[fact.key] = {
            "statement": fact.statement, "quote": fact.quote, "source": fact.source, "internal": fact.internal,
            "item_id": str(fact.item_id) if fact.item_id else None, "item_title": fact.item.title if fact.item_id else "",
            "chunk_id": str(fact.chunk_id) if fact.chunk_id else None,
            "label": clause_label(fact.chunk.part.name if fact.chunk.part else "", fact.chunk.heading) if fact.chunk_id else "",
        }
    sections = [
        {"heading": s.get("heading", ""), "sentences": [
            {"id": x["id"], "text": x["text"], "facts": [k for k in x["facts"] if k in facts]} for x in s["sentences"]
        ]}
        for s in version.content.get("sections", [])
    ]
    return version, {"sections": sections}, facts


@transaction.atomic
def publish(actor, draft, override=False, share_items=()):
    """Publish after a fresh check. Warnings need override=True; records in share_items are shared first."""
    draft = Draft.objects.select_for_update().get(pk=draft.pk)
    shareable = {u["item_id"] for u in unshared_citations(draft, actor) if u["can_share"]}
    for item in Item.objects.filter(pk__in=[i for i in map(str, share_items) if i in shareable]):
        record_services.set_private(actor, item, False)
    warnings = check(draft, actor)
    noticed = [key for key in ("private_wording", "unshared", "figures", "wording") if warnings[key]]
    if noticed and not override:
        raise NeedsConfirmation(warnings)
    removed = {u["item_id"] for u in warnings["unshared"]}
    version, content, facts = _snapshot(draft, removed)
    publication = Publication.objects.create(
        project=draft.project, draft=draft, number=draft.publications.count() + 1, version=version, title=draft.title,
        content=content, facts=facts, published_by=actor, overridden=bool(noticed),
        cited_items=sorted({f["item_id"] for f in facts.values() if f["item_id"]}),
    )
    record_audit(
        actor, "draft.published", draft, publication=publication.number, version=version.number,
        warning_count=sum(len(warnings[key]) for key in noticed),
        # The private details are kept for the author only; see history().
        private_to=str(actor.pk) if publication.overridden else None,
        private_details={key: warnings[key] for key in ("private_wording", "unshared", "figures", "wording")} if publication.overridden else None,
    )
    return publication


def history(draft, viewer):
    """The draft's audit history. Private details of an override are shown only to the person who overrode."""
    entries = AuditLog.objects.filter(entity_type="drafting.draft", entity_id=str(draft.pk)).select_related("actor_user").order_by("created_at")
    shown = []
    for entry in entries:
        data = dict(entry.before_after)
        details = data.pop("private_details", None)
        mine = data.pop("private_to", None) == str(viewer.pk)
        shown.append({
            "action": entry.action, "at": entry.created_at, "by": entry.actor_user.display_name or entry.actor_user.username if entry.actor_user else "Threadline",
            "changes": {k: v for k, v in data.items() if k in {"publication", "version", "warning_count", "kind", "fact", "name"}},
            "private_details": details if mine else None,
        })
    return shown


def published_for(project, event=None):
    """Published work, which everyone on the project may read: all of it, or one event's."""
    publications = Publication.objects.filter(project=project).select_related("draft", "published_by").order_by("-created_at")
    if event is not None:
        filed = event.item_links.filter(unlinked_at__isnull=True).values("item_id")
        publications = publications.filter(draft__event=event) | publications.filter(draft__item_id__in=filed)
    return publications
