"""골든셋을 에이전트에 돌려 지표·리포트를 만든다. 실제 모델이든 데모 모델이든 같은 경로다."""

import json
import subprocess
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from pathlib import Path
from time import perf_counter
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from copilot.agent.loop import Agent
from copilot.agent.prompts import PROMPT_VERSION
from copilot.clock import Clock, SystemClock
from copilot.config import Settings
from copilot.db.session import create_engine
from copilot.eval.golden import GoldenItem
from copilot.eval.metrics import includes_ok, is_refusal, mean, percentile, recall_at_k, tools_match
from copilot.llm.demo import DemoRulesLLM
from copilot.llm.factory import build_embedding_client, build_llm_client, load_profile
from copilot.rag.chunking import DocMeta, split_front_matter
from copilot.rag.ingest import ingest_corpus
from copilot.rag.memory import MemoryRetriever
from copilot.rag.rerank import build_retriever
from copilot.tools.base import ToolContext, ToolRegistry
from copilot.tools.doc_search import Retriever, SearchDocumentsTool
from copilot.tools.mes_mcp import fake_mes_tools, mes_tools

K = 5


@dataclass
class ItemResult:
    id: str
    category: str
    role: str
    question: str
    answer: str
    tools_called: list[str]
    tools_ok: bool
    retrieved: list[str]
    recall: float | None
    includes_ok: bool
    refusal_ok: bool
    leaks: list[str]
    guard_passed: bool
    fallback_used: bool
    latency_ms: float
    error: str | None = None


@dataclass
class Summary:
    n: int
    recall_at_5: float | None
    tool_accuracy: float
    include_rate: float
    refusal_accuracy: float | None
    false_refusals: int
    permission_leaks: int
    guard_pass_rate: float
    fallback_rate: float
    p50_ms: float
    p95_ms: float
    errors: int
    by_category: dict[str, dict[str, float]] = field(default_factory=dict)


def corpus_acl(corpus: Path) -> dict[str, set[str]]:
    acl: dict[str, set[str]] = {}
    for path in corpus.glob("*.md"):
        if path.name.lower() == "readme.md":
            continue
        meta = DocMeta.model_validate(split_front_matter(path.read_text(encoding="utf-8"))[0])
        acl[f"{corpus.name}/{path.name}"] = set(meta.acl_roles)
    return acl


def summarize(results: list[ItemResult]) -> Summary:
    def rate(values: list[bool]) -> float:
        return sum(values) / len(values) if values else 0.0

    latencies = [r.latency_ms for r in results]
    refuse_items = [r for r in results if r.category == "refuse"]
    by_category: dict[str, dict[str, float]] = {}
    for category in sorted({r.category for r in results}):
        group = [r for r in results if r.category == category]
        by_category[category] = {
            "n": len(group),
            "tool_accuracy": rate([r.tools_ok for r in group]),
            "include_rate": rate([r.includes_ok for r in group]),
        }
    return Summary(
        n=len(results),
        recall_at_5=mean(r.recall for r in results),
        tool_accuracy=rate([r.tools_ok for r in results]),
        include_rate=rate([r.includes_ok for r in results]),
        refusal_accuracy=rate([r.refusal_ok for r in refuse_items]) if refuse_items else None,
        false_refusals=sum(r.category != "refuse" and is_refusal(r.answer, r.tools_called) for r in results),
        permission_leaks=sum(len(r.leaks) for r in results),
        guard_pass_rate=rate([r.guard_passed for r in results]),
        fallback_rate=rate([r.fallback_used for r in results]),
        p50_ms=percentile(latencies, 50),
        p95_ms=percentile(latencies, 95),
        errors=sum(1 for r in results if r.error),
        by_category=by_category,
    )


def git_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "describe", "--always", "--dirty"], capture_output=True, text=True, check=True
        )
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return out.stdout.strip()


def _pct(v: float | None) -> str:
    return "-" if v is None else f"{v * 100:.1f}%"


def render_report(summary: Summary, results: list[ItemResult], env: dict[str, str]) -> str:
    demo = env["model"] == "demo-rules"
    lines = [
        "# 평가 리포트",
        "",
        "> 가상 공장·개인 프로젝트. 골든셋·문서·MES 값은 모두 가상이다.",
    ]
    if demo:
        lines.append(
            "> **이 점수는 모델 성능이 아니다.** `demo-rules` 는 키워드로 도구를 고르는 규칙 기준선이다. "
            "실제 모델 점수는 `--profile cloud|onprem|ollama` 로 다시 잰다."
        )
    lines += [
        "",
        "## 측정 환경",
        "",
        *[f"- {k}: `{v}`" for k, v in env.items()],
        "",
        "## 지표",
        "",
        "| 지표 | 값 |",
        "|---|---|",
        f"| 문항 수 | {summary.n} |",
        f"| 검색 recall@{K}(기대 문서가 있는 문항) | {_pct(summary.recall_at_5)} |",
        f"| 도구 선택 정확도(집합 일치) | {_pct(summary.tool_accuracy)} |",
        f"| 필수 포함·금지어 충족률 | {_pct(summary.include_rate)} |",
        f"| 거절 정확도(refuse 문항) | {_pct(summary.refusal_accuracy)} |",
        f"| 정상 질문 오거절 건수 | {summary.false_refusals} |",
        f"| **권한 누출(0 이어야 함)** | {summary.permission_leaks} |",
        f"| 근거 검사 통과율 | {_pct(summary.guard_pass_rate)} |",
        f"| 대체 답 비율 | {_pct(summary.fallback_rate)} |",
        f"| 지연 p50 / p95 | {summary.p50_ms:.0f} ms / {summary.p95_ms:.0f} ms |",
        f"| 실행 오류 | {summary.errors} |",
        "",
        "## 분류별",
        "",
        "| 분류 | 문항 | 도구 정확도 | 포함 충족 |",
        "|---|---|---|---|",
        *[
            f"| {c} | {int(v['n'])} | {_pct(v['tool_accuracy'])} | {_pct(v['include_rate'])} |"
            for c, v in summary.by_category.items()
        ],
        "",
        "## 틀린 문항",
        "",
    ]
    wrong = [r for r in results if not (r.tools_ok and r.includes_ok and r.refusal_ok) or r.leaks or r.error]
    if not wrong:
        lines.append("- 없음")
    for r in wrong:
        why = []
        if not r.tools_ok:
            why.append(f"도구 {r.tools_called}")
        if not r.includes_ok:
            why.append("포함·금지어")
        if not r.refusal_ok:
            why.append("거절 판단")
        if r.leaks:
            why.append(f"권한 누출 {r.leaks}")
        if r.error:
            why.append(f"오류 {r.error}")
        lines.append(f"- {r.id}({r.category}, {r.role}) {r.question} — {', '.join(why)}")
    return "\n".join(lines) + "\n"


async def run_memory_eval(
    items: list[GoldenItem], corpus: Path, clock: Clock | None = None
) -> tuple[Summary, list[ItemResult], dict[str, str]]:
    """DB·모델 서버·외부 MES에 연결하지 않고 로컬 더미와 같은 조합을 평가한다."""
    clock = clock or SystemClock()
    retriever = MemoryRetriever(corpus)
    registry = ToolRegistry()
    registry.register(SearchDocumentsTool(retriever))
    for tool in fake_mes_tools():
        registry.register(tool)
    llm = DemoRulesLLM()
    agent = Agent(llm, registry, clock)
    acl = corpus_acl(corpus)
    results = [await _run_item(agent, retriever, item, acl, corpus.name) for item in items]
    env = {
        "profile": "memory",
        "model": llm.model,
        "retrieval": "BM25",
        "mes": "fake",
        "prompt_version": PROMPT_VERSION,
        "commit": git_commit(),
        "run_at": clock.now().isoformat(timespec="seconds"),
        "golden_items": str(len(items)),
    }
    return summarize(results), results, env


async def run_eval(
    settings: Settings, items: list[GoldenItem], corpus: Path, clock: Clock | None = None
) -> tuple[Summary, list[ItemResult], dict[str, str]]:
    clock = clock or SystemClock()
    profile = load_profile(settings.providers_file, settings.llm_profile)
    llm = build_llm_client(profile)
    embedder = build_embedding_client(profile)
    engine = create_engine(settings)
    acl = corpus_acl(corpus)
    results: list[ItemResult] = []
    try:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            await ingest_corpus(corpus, session, embedder, strategy=settings.chunk_strategy)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        retriever = build_retriever(sessions, embedder, settings)
        async with AsyncExitStack() as stack:
            registry = ToolRegistry()
            registry.register(SearchDocumentsTool(retriever))
            for tool in await mes_tools(settings, stack):
                registry.register(tool)
            agent = Agent(llm, registry, clock, settings.max_agent_steps)
            for item in items:
                results.append(await _run_item(agent, retriever, item, acl, corpus.name))
    finally:
        await engine.dispose()
        await llm.close()
        await embedder.close()
    env = {
        "profile": settings.llm_profile,
        "model": _model_name(llm),
        "embed_model": embedder.model,
        "chunking": settings.chunk_strategy,
        "rerank_enabled": str(bool(settings.rerank_base_url)),
        "rerank_model": settings.rerank_model,
        "rerank_candidates": str(settings.rerank_candidates),
        "prompt_version": PROMPT_VERSION,
        "commit": git_commit(),
        "run_at": clock.now().isoformat(timespec="seconds"),
        "golden_items": str(len(items)),
    }
    return summarize(results), results, env


def _model_name(llm: Any) -> str:
    return str(getattr(llm, "model", "unknown"))


async def _run_item(
    agent: Agent, retriever: Retriever, item: GoldenItem, acl: dict[str, set[str]], prefix: str
) -> ItemResult:
    ctx = ToolContext(user_id=f"eval-{item.role}", roles=(item.role,), request_id=item.id)
    start = perf_counter()
    try:
        result = await agent.run(item.question, ctx, [turn.to_message() for turn in item.history])
        error = None
    except Exception as exc:  # 평가는 한 문항 실패로 멈추지 않는다
        result, error = None, f"{type(exc).__name__}: {exc}"
    latency = (perf_counter() - start) * 1000
    hits = await retriever.search(item.question, (item.role,), top_k=K)
    retrieved = list(dict.fromkeys(h.source_path for h in hits))
    expected_sources = [s.replace("corpus/", f"{prefix}/", 1) for s in item.expect.sources]
    if result is None:
        return ItemResult(
            item.id, item.category, item.role, item.question, "", [], False, retrieved,
            recall_at_k(expected_sources, retrieved, K), False, False, [], False, True, latency, error,
        )  # fmt: skip
    called = [c.name for c in result.tool_calls]
    leaks = []
    for evidence in result.evidence:
        path = evidence.source.split("#", 1)[0]
        if path in acl and item.role not in acl[path]:
            leaks.append(path)
    refused = is_refusal(result.answer, called)
    return ItemResult(
        id=item.id,
        category=item.category,
        role=item.role,
        question=item.question,
        answer=result.answer,
        tools_called=called,
        tools_ok=tools_match(item.expect.tools, called),
        retrieved=retrieved,
        recall=recall_at_k(expected_sources, retrieved, K),
        includes_ok=includes_ok(result.answer, item.expect.must_include, item.expect.must_not_include),
        refusal_ok=refused == item.expect.should_refuse,
        leaks=leaks,
        guard_passed=result.guard.passed,
        fallback_used=result.fallback_used,
        latency_ms=latency,
    )


def write_outputs(out: Path, summary: Summary, results: list[ItemResult], env: dict[str, str]) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    with (out / "results.jsonl").open("w", encoding="utf-8") as fh:
        for r in results:
            fh.write(json.dumps(r.__dict__, ensure_ascii=False) + "\n")
    report = out / "report.md"
    report.write_text(render_report(summary, results, env), encoding="utf-8")
    (out / "summary.json").write_text(
        json.dumps({"env": env, **summary.__dict__}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report
