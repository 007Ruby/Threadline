"""Find the contract text relevant to a question.

Two strategies share one interface, so they can be compared and switched with CONTRACT_CONTEXT_MODE:
- HybridSearch: exact clause numbers, keywords and meaning, plus any amendments of what it finds.
- FullContract: every chunk, for small contracts or comparison.
"""
import re
from dataclasses import dataclass

from django.conf import settings
from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector
from django.db.models import Q
from pgvector.django import CosineDistance

from contracts.models import ContractChunk, ContractDocumentVersion, ContractPart

REF = re.compile(r"\b\d{1,2}\.\d{1,2}[A-Z]?\b")
STOP_WORDS = {"the", "and", "for", "what", "does", "this", "that", "with", "under", "our", "are", "can", "how", "when", "which"}
RRF_K = 60  # Standard reciprocal rank fusion constant.
EMBED_BATCH = 64


@dataclass(frozen=True)
class Passage:
    chunk_id: str
    part: str
    rank: int | None
    clause_refs: tuple[str, ...]
    heading: str
    text: str


def current_chunks(project):
    return ContractChunk.objects.filter(
        version__document__project=project,
        version__processing_status=ContractDocumentVersion.ProcessingStatus.READY,
    ).select_related("part")


def current_parts(project):
    """The parts of the contract in use, and of any amendments. One that only an older version had isn't here."""
    return ContractPart.objects.filter(
        project=project, chunks__version__processing_status=ContractDocumentVersion.ProcessingStatus.READY,
    ).select_related("document").distinct()


def ensure_embeddings(project, provider):
    """Embed chunks the first time they're searched, so adding a contract never needs the AI service."""
    missing = list(current_chunks(project).filter(embedding__isnull=True))
    for start in range(0, len(missing), EMBED_BATCH):
        batch = missing[start : start + EMBED_BATCH]
        for chunk, vector in zip(batch, provider.embed([f"{c.heading}\n{c.text}" for c in batch])):
            chunk.embedding = vector
        ContractChunk.objects.bulk_update(batch, ["embedding"])


def _to_passages(chunks):
    def priority(chunk):
        rank = chunk.part.precedence_rank if chunk.part else None
        return (rank is None, rank or 0, chunk.part.position if chunk.part else 0, chunk.position)

    return [
        Passage(
            chunk_id=str(chunk.pk),
            part=chunk.part.name if chunk.part else "",
            rank=chunk.part.precedence_rank if chunk.part else None,
            clause_refs=tuple(chunk.clause_refs),
            heading=chunk.heading,
            text=chunk.text,
        )
        for chunk in sorted(chunks, key=priority)
    ]


class FullContract:
    def passages(self, project, question):
        return _to_passages(current_chunks(project))


class HybridSearch:
    def __init__(self, provider=None, limit=8, candidates=20):
        self.provider, self.limit, self.candidates = provider, limit, candidates

    def passages(self, project, question):
        chunks = current_chunks(project)
        refs = REF.findall(question)
        exact = list(chunks.filter(clause_refs__overlap=refs)[:10]) if refs else []
        fused = self._fuse([self._keyword_ids(chunks, question), self._vector_ids(project, chunks, question)])
        selected = {chunk.pk: chunk for chunk in exact}
        for chunk in chunks.filter(pk__in=fused[: self.limit]):
            selected[chunk.pk] = chunk
        # Add every other part's version of the same clause, so an amendment is never missing.
        found_refs = {ref for chunk in selected.values() for ref in chunk.clause_refs}
        if found_refs:
            for chunk in chunks.filter(clause_refs__overlap=list(found_refs)):
                selected.setdefault(chunk.pk, chunk)
        return _to_passages(selected.values())

    def _keyword_ids(self, chunks, question):
        words = [word for word in re.findall(r"[a-z0-9]{3,}", question.lower()) if word not in STOP_WORDS]
        if not words:
            return []
        query = SearchQuery(words[0])
        for word in words[1:]:
            query |= SearchQuery(word)  # Any word may match. The rank rewards matching more.
        ranked = chunks.annotate(score=SearchRank(SearchVector("heading", "text"), query)).filter(score__gt=0)
        return list(ranked.order_by("-score").values_list("pk", flat=True)[: self.candidates])

    def _vector_ids(self, project, chunks, question):
        if self.provider is None:
            return []
        ensure_embeddings(project, self.provider)
        vector = self.provider.embed([question])[0]
        nearest = chunks.filter(~Q(embedding=None)).order_by(CosineDistance("embedding", vector))
        return list(nearest.values_list("pk", flat=True)[: self.candidates])

    @staticmethod
    def _fuse(rankings):
        """Reciprocal rank fusion: items ranked well by several methods rise to the top."""
        scores = {}
        for ranking in rankings:
            for position, pk in enumerate(ranking):
                scores[pk] = scores.get(pk, 0) + 1 / (RRF_K + position + 1)
        return sorted(scores, key=scores.get, reverse=True)


def contract_strategy(provider):
    if settings.CONTRACT_CONTEXT_MODE == "full":
        return FullContract()
    return HybridSearch(provider)
