import shutil
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from copilot.config import Settings
from copilot.db.models import Chunk, Document
from copilot.db.session import create_engine, run_db
from copilot.llm.embedding import FakeEmbeddingClient
from copilot.rag.ingest import ingest_corpus


@pytest.mark.integration
def test_ingest_is_idempotent_and_incremental(database_url: str, tmp_path: Path) -> None:
    corpus = tmp_path / f"corpus_{uuid4().hex[:8]}"
    shutil.copytree("corpus", corpus)
    settings = Settings(database_url=database_url)

    async def exercise() -> None:
        engine = create_engine(settings)
        embedder = FakeEmbeddingClient(settings.embed_dim)
        try:
            async with AsyncSession(engine, expire_on_commit=False) as session:
                first = await ingest_corpus(corpus, session, embedder)
                assert (first.added, first.updated, first.skipped) == (8, 0, 0)
                assert first.chunks > 8

                second = await ingest_corpus(corpus, session, embedder)
                assert (second.added, second.updated, second.skipped, second.chunks) == (0, 0, 8, 0)

                for strategy in ("fixed", "table_split", "heading"):
                    changed = await ingest_corpus(corpus, session, embedder, strategy=strategy)
                    assert changed.updated == 8
                    repeated = await ingest_corpus(corpus, session, embedder, strategy=strategy)
                    assert repeated.skipped == 8 and repeated.chunks == 0

                target = corpus / "std_aging.md"
                target.write_text(target.read_text(encoding="utf-8") + "\n추가 문단.\n", encoding="utf-8")
                (corpus / "sop_tray_load.md").unlink()
                third = await ingest_corpus(corpus, session, embedder)
                assert (third.updated, third.skipped, third.deleted) == (1, 6, 1)

                prefix = f"{corpus.name}/"
                docs = await session.scalar(
                    select(func.count()).select_from(Document).where(Document.source_path.startswith(prefix))
                )
                assert docs == 7
                models = await session.scalars(
                    select(Chunk.embed_model)
                    .join(Document)
                    .where(Document.source_path.startswith(prefix))
                    .distinct()
                )
                assert list(models) == [embedder.model]
        finally:
            await engine.dispose()

    run_db(exercise())


@pytest.mark.integration
def test_embed_model_change_reingests(database_url: str, tmp_path: Path) -> None:
    corpus = tmp_path / f"corpus_{uuid4().hex[:8]}"
    corpus.mkdir()
    shutil.copy("corpus/std_aging.md", corpus / "std_aging.md")
    settings = Settings(database_url=database_url)

    class OtherModel(FakeEmbeddingClient):
        model = "fake-hash-v2"

    async def exercise() -> None:
        engine = create_engine(settings)
        try:
            async with AsyncSession(engine, expire_on_commit=False) as session:
                await ingest_corpus(corpus, session, FakeEmbeddingClient(settings.embed_dim))
                again = await ingest_corpus(corpus, session, OtherModel(settings.embed_dim))
                assert again.updated == 1
        finally:
            await engine.dispose()

    run_db(exercise())
