"""로컬 더미 전용. 문서와 역할 필터가 있는 BM25 인덱스를 메모리에 유지한다."""

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from copilot.rag.chunking import chunk_markdown, embedding_text
from copilot.rag.hybrid import SearchHit
from copilot.rag.ingest import load_corpus
from copilot.rag.keyword import IndexEntry, KeywordIndex


class MemoryRetriever:
    def __init__(self, corpus: Path) -> None:
        self.hits: dict[str, SearchHit] = {}
        entries: list[IndexEntry] = []
        for doc in load_corpus(corpus):
            meta = doc.meta
            for chunk in chunk_markdown(doc.body):
                key = str(uuid5(NAMESPACE_URL, f"{doc.source_path}#{chunk.ordinal}"))
                entries.append(IndexEntry(key, frozenset(meta.acl_roles), embedding_text(meta.title, chunk)))
                self.hits[key] = SearchHit(
                    key,
                    meta.title,
                    doc.source_path,
                    meta.doc_type,
                    chunk.heading_path,
                    chunk.text,
                    0.0,
                    None,
                    None,
                )
        if not entries:
            raise ValueError("더미 검색에 사용할 corpus 문서가 없습니다")
        self.index = KeywordIndex(entries)

    async def search(self, query: str, roles: Sequence[str], top_k: int = 5) -> list[SearchHit]:
        return [
            replace(self.hits[key], score=score, keyword_rank=rank)
            for rank, (key, score) in enumerate(self.index.search(query, roles, top_k), 1)
        ]
