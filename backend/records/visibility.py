"""Who can see which item. Every read of items for a person, and every AI prompt, goes through here.

An item is in one of three states:
- unfiled (not filed under any event): only its owner sees it, not even that it exists;
- shared (filed, the default): every project member sees it on its events;
- private (filed with "Keep private"): only its owner sees it, still attached to its events.

Colleagues get no placeholder or count for items they can't see.
"""
from django.db.models import Exists, OuterRef, Q

from records.models import Item, ItemEventLink


def _filed():
    return Exists(ItemEventLink.objects.filter(item=OuterRef("pk"), unlinked_at__isnull=True))


def shared_items(project):
    """Items every member of the project can see: filed and not kept private."""
    return Item.objects.filter(project=project, private=False, binned_at__isnull=True).filter(_filed())


def visible_items(user, project):
    """Items this person can see: their own, in any state, and everything shared."""
    return Item.objects.filter(project=project).filter(Q(owner=user) | Q(private=False, binned_at__isnull=True) & Q(_filed()))


def can_see(user, item):
    return visible_items(user, item.project).filter(pk=item.pk).exists()


def link_visible_to(user):
    """A filter for event links whose item this person can see. Linked items are filed, so: theirs, or not private."""
    return Q(item__owner=user) | Q(item__private=False)


def link_shared():
    """A filter for event links whose item every member can see."""
    return Q(item__private=False)


def published_uses(item):
    """Titles of published documents that cite this item. Such an item can't be made private or unfiled."""
    from records.models import DocumentVersion

    versions = item.cited_by_versions.filter(status=DocumentVersion.Status.ISSUED).select_related("item")
    return list(dict.fromkeys(f"{v.item.title} v{v.version}" for v in versions.order_by("item__title", "version")))


# The AI rule: an AI output may only use sources that everyone who will see the output can see.
# Each AI feature names who will see its output: one person (a viewer) or the whole project (no viewer).

def links_for_audience(viewer=None):
    """A filter for event links the AI may read for this audience: the viewer's visible records, or shared ones."""
    return link_visible_to(viewer) if viewer is not None else link_shared()


def items_for_audience(project, viewer=None):
    """Items the AI may read for this audience: the viewer's visible items, or only shared items."""
    return visible_items(viewer, project) if viewer is not None else shared_items(project)
