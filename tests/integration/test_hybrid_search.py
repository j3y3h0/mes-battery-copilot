import shutil
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from copilot.config import Settings
from copilot.db.session import create_engine, run_db
from copilot.llm.embedding import FakeEmbeddingClient
from copilot.rag.hybrid import HybridRetriever, SearchHit
from copilot.rag.ingest import ingest_corpus


def _search(
    database_url: str, tmp_path: Path, queries: list[tuple[str, list[str], str]]
) -> list[list[SearchHit]]:
    corpus = tmp_path / f"corpus_{uuid4().hex[:8]}"
    shutil.copytree("corpus", corpus)
    settings = Settings(database_url=database_url)

    async def exercise() -> list[list[SearchHit]]:
        engine = create_engine(settings)
        embedder = FakeEmbeddingClient(settings.embed_dim)
        try:
            async with AsyncSession(engine, expire_on_commit=False) as session:
                await ingest_corpus(corpus, session, embedder)
            retriever = HybridRetriever(async_sessionmaker(engine, expire_on_commit=False), embedder)
            results = []
            for query, roles, mode in queries:
                hits = await retriever.search(query, roles, top_k=50, candidates=50, mode=mode)
                results.append([h for h in hits if h.source_path.startswith(f"{corpus.name}/")])
            return results
        finally:
            await engine.dispose()

    return run_db(exercise())


@pytest.mark.integration
def test_permission_filter_blocks_8d_for_operator(database_url: str, tmp_path: Path) -> None:
    query = "CHG-03 용량 미달 8D 근본 원인"
    operator, quality = _search(
        database_url, tmp_path, [(query, ["operator"], "hybrid"), (query, ["quality"], "hybrid")]
    )
    assert operator
    assert all(h.doc_type not in {"report_8d", "manual"} for h in operator)
    assert quality[0].source_path.endswith("report_8d_capacity_low.md")


@pytest.mark.integration
@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("CHG_CONTACT_NG 알람 뜨면 뭐부터 확인해?", "sop_contact_ng.md"),
        ("RCP-FORM-P55 레시피가 다르면 투입해도 돼?", "sop_tray_load.md"),
        ("AGR_TEMP_DEV 30분 넘으면 트레이는?", "std_aging.md"),
    ],
)
def test_hybrid_and_keyword_find_target(database_url: str, tmp_path: Path, query: str, expected: str) -> None:
    hybrid, keyword = _search(
        database_url, tmp_path, [(query, ["operator"], "hybrid"), (query, ["operator"], "keyword")]
    )
    assert expected in {Path(h.source_path).name for h in hybrid[:3]}
    assert Path(keyword[0].source_path).name == expected
    assert all(h.keyword_rank is not None for h in keyword)
    assert all(h.vector_rank is None for h in keyword)
