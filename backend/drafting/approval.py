"""Approving internal content before it leaves Threadline.

Internal content is an email nobody outside the company sent or received, or a note typed into Threadline (see
accounts/domains.py). A draft may use it, but before a claim is downloaded, or an RFI or response is downloaded or
copied, its author approves each internal fact. Unticking a fact rejects it, so the author redrafts first. Files
attached to internal records are offered too, and only the ones picked become appendices.

The server checks approval on every download and copy, whatever the screen sent. Approval belongs to one version
and is recorded in the audit history.
"""
from django.db import transaction

from audit.services import record_audit
from drafting.models import DraftFact, InternalApproval
from drafting.services import set_rejected


class NeedsApproval(Exception):
    def __init__(self, needed):
        super().__init__("Approve the internal content first.")
        self.needed = needed


def _used_keys(version):
    return {key for section in version.content.get("sections", []) for s in section["sentences"] for key in s["facts"]}


def internal_facts(version):
    """The internal facts this version relies on, in the order of their keys."""
    facts = version.draft.facts.filter(
        key__in=_used_keys(version), source=DraftFact.Source.RECORD, internal=True, item__isnull=False,
    ).select_related("item")
    return sorted(facts, key=lambda f: int(f.key[1:]))


def internal_files(version):
    """Files attached to the internal records this version cites: each may become an appendix if picked."""
    files, seen = [], set()
    for fact in internal_facts(version):
        for attachment in fact.item.attachments.all().order_by("filename"):
            if attachment.pk not in seen:
                seen.add(attachment.pk)
                files.append((attachment, fact.item))
    return files


def approval_needed(version):
    """What the popup lists for this version, and whether it's already approved."""
    facts, files = internal_facts(version), internal_files(version)
    approval = InternalApproval.objects.filter(version=version).first()
    approved = approval is not None and {f.key for f in facts} <= set(approval.facts)
    return {
        "version": version.number,
        "needed": bool(facts),
        "approved": approved or not facts,
        "facts": [{"key": f.key, "statement": f.statement, "quote": f.quote, "record": f.item.title} for f in facts],
        "files": [{"id": str(a.pk), "filename": a.filename, "record": item.title} for a, item in files],
        "appendix_files": [str(pk) for pk in approval.appendix_files] if approval else [],
    }


def require_approval(version):
    """Raise NeedsApproval unless this version's internal content is approved (or it uses none)."""
    needed = approval_needed(version)
    if not needed["approved"]:
        raise NeedsApproval(needed)
    return needed


@transaction.atomic
def approve(actor, version, fact_keys, file_ids):
    """Approve the ticked facts and pick appendix files. Unticked facts are rejected instead; returns their keys."""
    facts = {f.key: f for f in internal_facts(version)}
    ticked = {str(k) for k in fact_keys} & set(facts)
    unticked = [key for key in facts if key not in ticked]
    if unticked:
        # Only the author can change the draft. Anyone else can approve as it stands, or leave it.
        if actor.pk != version.draft.author_id:
            raise PermissionError("Only the author can reject facts. Approve them all, or ask the author to change the draft.")
        for key in unticked:
            set_rejected(actor, facts[key], True)
        return unticked
    allowed = {str(a.pk) for a, _ in internal_files(version)}
    chosen = sorted(str(f) for f in file_ids if str(f) in allowed)
    InternalApproval.objects.update_or_create(
        version=version, defaults={"approved_by": actor, "facts": sorted(facts), "appendix_files": chosen},
    )
    record_audit(
        actor, "draft.internal_approved", version.draft, version=version.number, facts=sorted(facts), appendix_files=chosen,
    )
    return []
