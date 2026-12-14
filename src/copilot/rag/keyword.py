"""BM25 키워드 인덱스(메모리). 적재가 끝나면 rebuild 한다."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from rank_bm25 import BM25Okapi
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from copilot.db.models import Chunk, Document
from copilot.rag.chunking import ChunkDraft, embedding_text
from copilot.rag.tokenize import query_terms, tokenize


@dataclass(frozen=True)
class IndexEntry:
    chunk_id: str
    acl_roles: frozenset[str]
    text: str


class KeywordIndex:
    def __init__(self, entries: Iterable[IndexEntry] = ()) -> None:
        self.rebuild(entries)

    def rebuild(self, entries: Iterable[IndexEntry]) -> None:
        self.entries = list(entries)
        corpus = [tokenize(e.text) for e in self.entries]
        self._bm25 = BM25Okapi(corpus) if self.entries else None

    def __len__(self) -> int:
        return len(self.entries)

    def search(self, query: str, roles: Sequence[str], k: int) -> list[tuple[str, float]]:
        """권한 있는 청크만, 점수 > 0 인 것을 높은 순으로 k 개."""
        if self._bm25 is None or not roles:
            return []
        terms = query_terms(query)
        if not terms:
            return []
        allowed = set(roles)
        scores = self._bm25.get_scores(terms)
        ranked = sorted(
            (
                (e.chunk_id, float(s))
                for e, s in zip(self.entries, scores, strict=True)
                if s > 0 and e.acl_roles & allowed
            ),
            key=lambda x: (-x[1], x[0]),
        )
        return ranked[:k]

    @classmethod
    async def load(cls, session: AsyncSession) -> "KeywordIndex":
        rows = await session.execute(
            select(
                Chunk.id, Chunk.heading_path, Chunk.text, Chunk.ordinal, Document.title, Document.acl_roles
            )
            .join(Document)
            .order_by(Document.source_path, Chunk.ordinal)
        )
        return cls(
            IndexEntry(
                str(cid),
                frozenset(acl),
                embedding_text(title, ChunkDraft(ordinal, heading, text)),
            )
            for cid, heading, text, ordinal, title, acl in rows
        )
