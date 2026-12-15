"""하이브리드 검색: 벡터 후보 + 키워드(BM25) 후보 → RRF → (리랭커) → top_k."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import array
from sqlalchemy.ext.asyncio import AsyncSession

from copilot.db.models import Chunk, Document
from copilot.llm.embedding import EmbeddingClient
from copilot.rag.keyword import KeywordIndex
from copilot.rag.vector import vector_search


@dataclass(frozen=True)
class SearchHit:
    chunk_id: str
    document_title: str
    source_path: str
    doc_type: str
    heading_path: str
    text: str
    score: float
    vector_rank: int | None
    keyword_rank: int | None


def rrf_merge(rankings: Sequence[Sequence[str]], k: int = 60) -> list[tuple[str, float]]:
    """Reciprocal Rank Fusion. 순위만 쓰므로 점수 척도가 다른 두 검색을 섞을 수 있다. 동점은 id 순."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda x: (-x[1], x[0]))


class Reranker(Protocol):
    async def rerank(self, query: str, hits: list[SearchHit]) -> list[SearchHit]: ...


class NoopReranker:
    async def rerank(self, query: str, hits: list[SearchHit]) -> list[SearchHit]:
        return hits


type SessionFactory = Callable[[], AsyncSession]


class HybridRetriever:
    def __init__(
        self,
        sessions: SessionFactory,
        embedder: EmbeddingClient,
        keyword: KeywordIndex | None = None,
        reranker: Reranker | None = None,
        default_candidates: int = 20,
    ) -> None:
        self.sessions = sessions
        self.embedder = embedder
        self.default_candidates = default_candidates
        self.keyword = keyword
        self.reranker = reranker or NoopReranker()

    async def refresh(self) -> None:
        async with self.sessions() as session:
            self.keyword = await KeywordIndex.load(session)

    async def search(
        self,
        query: str,
        roles: Sequence[str],
        top_k: int = 5,
        candidates: int | None = None,
        mode: str = "hybrid",
    ) -> list[SearchHit]:
        candidates = max(top_k, self.default_candidates if candidates is None else candidates)
        if not roles or not query.strip():
            return []
        if self.keyword is None:
            await self.refresh()
        assert self.keyword is not None
        vector_ids: list[str] = []
        keyword_ids: list[str] = []
        async with self.sessions() as session:
            if mode in ("hybrid", "vector"):
                [qvec] = await self.embedder.embed([query])
                vector_ids = [cid for cid, _ in await vector_search(session, qvec, roles, candidates)]
            if mode in ("hybrid", "keyword"):
                keyword_ids = [cid for cid, _ in self.keyword.search(query, roles, candidates)]
            merged = rrf_merge([vector_ids, keyword_ids])[: max(top_k, candidates)]
            hits = await self._load(session, merged, roles, vector_ids, keyword_ids)
        reranked = await self.reranker.rerank(query, hits)
        return reranked[:top_k]

    @staticmethod
    async def _load(
        session: AsyncSession,
        merged: list[tuple[str, float]],
        roles: Sequence[str],
        vector_ids: list[str],
        keyword_ids: list[str],
    ) -> list[SearchHit]:
        if not merged:
            return []
        rows = await session.execute(
            select(Chunk, Document)
            .join(Document)
            .where(
                Chunk.id.in_([UUID(cid) for cid, _ in merged]),
                Document.acl_roles.overlap(array(list(roles))),  # 두 번째 방어선
            )
        )
        found = {str(chunk.id): (chunk, doc) for chunk, doc in rows}
        hits = []
        for cid, score in merged:
            if cid not in found:
                continue
            chunk, doc = found[cid]
            hits.append(
                SearchHit(
                    chunk_id=cid,
                    document_title=doc.title,
                    source_path=doc.source_path,
                    doc_type=doc.doc_type,
                    heading_path=chunk.heading_path,
                    text=chunk.text,
                    score=score,
                    vector_rank=vector_ids.index(cid) + 1 if cid in vector_ids else None,
                    keyword_rank=keyword_ids.index(cid) + 1 if cid in keyword_ids else None,
                )
            )
        return hits
