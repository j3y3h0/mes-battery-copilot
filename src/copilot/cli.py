"""명령줄 도구: `python -m copilot.cli <명령>`."""

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from copilot.config import Settings
from copilot.db.session import create_engine, run_db
from copilot.llm.factory import build_embedding_client, load_profile
from copilot.rag.ingest import ingest_corpus


async def _ingest(settings: Settings, corpus: Path) -> dict[str, object]:
    profile = load_profile(settings.providers_file, settings.llm_profile)
    embedder = build_embedding_client(profile)
    if embedder.dim != settings.embed_dim:
        raise SystemExit(f"임베딩 차원({embedder.dim})과 COPILOT_EMBED_DIM({settings.embed_dim})이 다릅니다")
    engine = create_engine(settings)
    try:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            report = await ingest_corpus(corpus, session, embedder)
    finally:
        await engine.dispose()
        await embedder.close()
    return {"profile": settings.llm_profile, "embed_model": embedder.model, **asdict(report)}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="copilot")
    sub = parser.add_subparsers(dest="command", required=True)
    ingest = sub.add_parser("ingest", help="corpus 마크다운을 DB 에 적재")
    ingest.add_argument("--corpus", type=Path, default=Path("corpus"))
    args = parser.parse_args(argv)
    settings = Settings()
    if args.command == "ingest":
        result = run_db(_ingest(settings, args.corpus))
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
