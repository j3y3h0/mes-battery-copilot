"""명령줄 도구: `python -m copilot.cli <명령>`."""

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from copilot.config import Settings
from copilot.db.session import create_engine, run_db
from copilot.eval.golden import load_golden
from copilot.eval.runner import run_eval, run_memory_eval, write_outputs
from copilot.eval.search import MODES, evaluate_search, write_search_report
from copilot.llm.factory import build_embedding_client, load_profile
from copilot.rag.ingest import ingest_corpus
from copilot.rag.rerank import build_retriever


async def _ingest(settings: Settings, corpus: Path) -> dict[str, object]:
    profile = load_profile(settings.providers_file, settings.llm_profile)
    embedder = build_embedding_client(profile)
    if embedder.dim != settings.embed_dim:
        raise SystemExit(f"임베딩 차원({embedder.dim})과 COPILOT_EMBED_DIM({settings.embed_dim})이 다릅니다")
    engine = create_engine(settings)
    try:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            report = await ingest_corpus(corpus, session, embedder, strategy=settings.chunk_strategy)
    finally:
        await engine.dispose()
        await embedder.close()
    return {
        "chunking": settings.chunk_strategy,
        "profile": settings.llm_profile,
        "embed_model": embedder.model,
        **asdict(report),
    }


async def _search(
    settings: Settings, query: str, roles: list[str], top_k: int, mode: str
) -> list[dict[str, object]]:
    embedder = build_embedding_client(load_profile(settings.providers_file, settings.llm_profile))
    engine = create_engine(settings)
    try:
        retriever = build_retriever(async_sessionmaker(engine, expire_on_commit=False), embedder, settings)
        hits = await retriever.search(query, roles, top_k=top_k, mode=mode)
    finally:
        await engine.dispose()
        await embedder.close()
    return [
        {
            "source": f"{h.source_path}#{h.heading_path}",
            "score": round(h.score, 4),
            "vector_rank": h.vector_rank,
            "keyword_rank": h.keyword_rank,
            "text": h.text[:120],
        }
        for h in hits
    ]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="copilot")
    sub = parser.add_subparsers(dest="command", required=True)
    ingest = sub.add_parser("ingest", help="corpus 마크다운을 DB 에 적재")
    ingest.add_argument("--corpus", type=Path, default=Path("corpus"))
    search = sub.add_parser("search", help="하이브리드 검색 시험")
    search.add_argument("query")
    search.add_argument("--role", action="append", required=True, help="operator|supervisor|quality|admin")
    search.add_argument("--top-k", type=int, default=5)
    search.add_argument("--mode", choices=["hybrid", "vector", "keyword"], default="hybrid")
    ev = sub.add_parser("eval", help="골든셋 평가(문서를 먼저 적재한다)")
    ev.add_argument("--golden", type=Path, default=Path("eval/golden.yaml"))
    ev.add_argument("--corpus", type=Path, default=Path("corpus"))
    backend = ev.add_mutually_exclusive_group()
    backend.add_argument("--memory", action="store_true", help="DB 없이 BM25·가상 MES·규칙 모델 평가")
    backend.add_argument("--profile", help="LLM 프로필(기본: COPILOT_LLM_PROFILE)")
    ev.add_argument("--out", type=Path, default=Path("eval/results/latest"))
    ev.add_argument("--fail-on-leak", action="store_true", help="권한 누출이 있으면 종료 코드 1")
    search_eval = sub.add_parser("eval-search", help="기대 문서가 있는 문항으로 검색 방식별 평가")
    search_eval.add_argument("--mode", choices=MODES, help="생략하면 세 방식을 모두 평가")
    search_eval.add_argument("--golden", type=Path, default=Path("eval/golden.yaml"))
    search_eval.add_argument("--corpus", type=Path, default=Path("corpus"))
    search_eval.add_argument("--profile", help="임베딩 설정을 읽을 프로필")
    search_eval.add_argument("--out", type=Path, default=Path("eval/results/latest"))
    args = parser.parse_args(argv)
    if args.command == "eval":
        items = load_golden(args.golden, args.corpus)
        if args.memory:
            task = run_memory_eval(items, args.corpus)
        else:
            settings = Settings()
            if args.profile:
                settings = settings.model_copy(update={"llm_profile": args.profile})
            task = run_eval(settings, items, args.corpus)
        summary, results, env = run_db(task)
        report = write_outputs(args.out, summary, results, env)
        print(report.read_text(encoding="utf-8"))
        return 1 if args.fail_on_leak and summary.permission_leaks else 0

    settings = Settings()
    if args.command == "ingest":
        result = run_db(_ingest(settings, args.corpus))
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.command == "search":
        hits = run_db(_search(settings, args.query, args.role, args.top_k, args.mode))
        print(json.dumps(hits, ensure_ascii=False, indent=2))
    elif args.command == "eval-search":
        if args.profile:
            settings = settings.model_copy(update={"llm_profile": args.profile})
        items = load_golden(args.golden, args.corpus)
        modes = (args.mode,) if args.mode else MODES
        search_report = run_db(evaluate_search(settings, items, args.corpus, modes))
        print(write_search_report(args.out, search_report), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
