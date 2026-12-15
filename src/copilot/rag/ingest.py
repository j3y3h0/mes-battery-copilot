"""문서 적재. 내용 해시와 임베딩 모델이 같으면 건너뛰고(멱등), 바뀐 문서만 청크를 다시 만든다."""

import asyncio
import hashlib
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from copilot.config import ChunkStrategy
from copilot.db.models import Chunk, Document
from copilot.llm.embedding import EmbeddingClient
from copilot.rag.chunking import DocMeta, chunk_markdown, embedding_text, split_front_matter


@dataclass
class IngestReport:
    added: int = 0
    updated: int = 0
    skipped: int = 0
    deleted: int = 0
    chunks: int = 0
    elapsed_ms: float = 0.0


@dataclass(frozen=True)
class ParsedDoc:
    source_path: str
    meta: DocMeta
    body: str
    content_hash: str


def parse_file(path: Path, source_path: str) -> ParsedDoc:
    raw = path.read_text(encoding="utf-8")
    meta, body = split_front_matter(raw)
    try:
        parsed = DocMeta.model_validate(meta)
    except ValueError as exc:
        raise ValueError(f"{source_path}: front matter 오류 — {exc}") from exc
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return ParsedDoc(source_path, parsed, body, digest)


def source_prefix(corpus: Path) -> str:
    return corpus.name


def load_corpus(corpus: Path) -> list[ParsedDoc]:
    """corpus 아래 마크다운을 읽어 파싱한다(README 제외). 파일 I/O 라서 스레드에서 부른다."""
    prefix = source_prefix(corpus)
    return [
        parse_file(path, f"{prefix}/{path.relative_to(corpus).as_posix()}")
        for path in sorted(corpus.rglob("*.md"))
        if path.name.lower() != "readme.md"
    ]


async def ingest_corpus(
    corpus: Path,
    session: AsyncSession,
    embedder: EmbeddingClient,
    *,
    strategy: ChunkStrategy = "heading",
    max_chars: int = 800,
    overlap: int = 100,
) -> IngestReport:
    start = perf_counter()
    report = IngestReport()
    prefix = source_prefix(corpus)
    seen: set[str] = set()
    for doc in await asyncio.to_thread(load_corpus, corpus):
        source_path = doc.source_path
        seen.add(source_path)
        existing = await session.scalar(select(Document).where(Document.source_path == source_path))
        # 기존 기본 설정의 인덱스는 그대로 재사용한다.
        digest = doc.content_hash
        if (strategy, max_chars, overlap) != ("heading", 800, 100):
            key = f"{digest}:{strategy}:{max_chars}:{overlap}"
            digest = hashlib.sha256(key.encode()).hexdigest()
        if existing is not None and existing.content_hash == digest:
            model = await session.scalar(
                select(Chunk.embed_model).where(Chunk.document_id == existing.id).limit(1)
            )
            if model in (None, embedder.model):
                report.skipped += 1
                continue
        drafts = chunk_markdown(doc.body, max_chars, overlap, strategy)
        vectors = await embedder.embed([embedding_text(doc.meta.title, d) for d in drafts])
        if existing is None:
            existing = Document(source_path=source_path)
            session.add(existing)
            report.added += 1
        else:
            await session.execute(delete(Chunk).where(Chunk.document_id == existing.id))
            report.updated += 1
        existing.title = doc.meta.title
        existing.doc_type = doc.meta.doc_type
        existing.acl_roles = list(doc.meta.acl_roles)
        existing.content_hash = digest
        await session.flush()
        for draft, vector in zip(drafts, vectors, strict=True):
            session.add(
                Chunk(
                    document_id=existing.id,
                    ordinal=draft.ordinal,
                    heading_path=draft.heading_path,
                    text=draft.text,
                    char_count=len(draft.text),
                    embedding=vector,
                    embed_model=embedder.model,
                )
            )
        report.chunks += len(drafts)
    gone = await session.scalars(
        select(Document).where(
            Document.source_path.startswith(f"{prefix}/"), Document.source_path.not_in(seen)
        )
    )
    for doc in gone.all():
        await session.delete(doc)
        report.deleted += 1
    await session.commit()
    report.elapsed_ms = (perf_counter() - start) * 1000
    return report
