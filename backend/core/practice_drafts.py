"""Drafts written here for practice, so the steps after writing can be tried without an OpenAI key."""
from drafting.models import Draft, DraftVersion, Publication


def draft(author, event, kind, title, text, *, published=False):
    """A finished draft of one sentence. published also shares it, so the next step is to send it."""
    made = Draft.objects.create(project=event.project, event=event, author=author, kind=kind, title=title, status=Draft.Status.READY)
    content = {"title": title, "sections": [{"heading": title, "sentences": [{"id": "S1", "text": text, "facts": []}]}]}
    version = DraftVersion.objects.create(draft=made, number=1, content=content)
    if published:
        Publication.objects.create(project=event.project, draft=made, number=1, version=version, title=title, content=content, published_by=author)
    return made
