"""생성 모델 호출 없이 같은 문항과 역할로 세 검색 방식을 평가한다."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import fmean

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from copilot.config import Settings
from copilot.db.session import create_engine
from copilot.eval.golden import GoldenItem
from copilot.eval.metrics import mrr_at_k, recall_at_k
from copilot.eval.runner import git_commit
from copilot.llm.factory import build_embedding_client, load_profile
from copilot.rag.ingest import ingest_corpus
from copilot.rag.rerank import build_retriever

MODES = ("hybrid", "vector", "keyword")


@dataclass
class SearchScores:
    mode: str
    recall_at_1: float
    recall_at_5: float
    mrr_at_10: float


@dataclass
class SearchReport:
    commit: str
    embed_model: str
    chunking: str
    questions: int
    scores: list[SearchScores]


async def evaluate_search(
    settings: Settings, items: list[GoldenItem], corpus: Path, modes: tuple[str, ...] = MODES
) -> SearchReport:
    questions = [i for i in items if i.expect.sources]
    if not questions:
        raise ValueError("검색 평가에 기대 문서가 있는 문항이 필요합니다")
    embedder = build_embedding_client(load_profile(settings.providers_file, settings.llm_profile))
    engine = create_engine(settings)
    try:
        async with AsyncSession(engine) as session:
            await ingest_corpus(corpus, session, embedder, strategy=settings.chunk_strategy)
        retriever = build_retriever(async_sessionmaker(engine, expire_on_commit=False), embedder, settings)
        scores = []
        for mode in modes:
            first, five, reciprocal = [], [], []
            for item in questions:
                hits = await retriever.search(item.question, (item.role,), top_k=10, mode=mode)
                ranked = [hit.source_path for hit in hits]
                expected = [s.replace("corpus/", f"{corpus.name}/", 1) for s in item.expect.sources]
                first.append(recall_at_k(expected, ranked, 1) or 0.0)
                five.append(recall_at_k(expected, ranked, 5) or 0.0)
                reciprocal.append(mrr_at_k(expected, ranked, 10) or 0.0)
            scores.append(SearchScores(mode, fmean(first), fmean(five), fmean(reciprocal)))
    finally:
        await engine.dispose()
        await embedder.close()
    return SearchReport(git_commit(), embedder.model, settings.chunk_strategy, len(questions), scores)


def write_search_report(out: Path, report: SearchReport) -> str:
    lines = [
        "# 검색 평가",
        "",
        f"커밋 `{report.commit}` · 임베딩 `{report.embed_model}` "
        f"· 청킹 `{report.chunking}` · {report.questions}문항",
        "",
        "| 검색 방식 | recall@1 | recall@5 | MRR@10 |",
        "|---|---:|---:|---:|",
        *[
            f"| {s.mode} | {s.recall_at_1:.3f} | {s.recall_at_5:.3f} | {s.mrr_at_10:.3f} |"
            for s in report.scores
        ],
    ]
    table = "\n".join(lines) + "\n"
    out.mkdir(parents=True, exist_ok=True)
    (out / "search.md").write_text(table, encoding="utf-8")
    (out / "search.json").write_text(json.dumps(asdict(report), indent=2) + "\n", encoding="utf-8")
    return table
