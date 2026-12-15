from pathlib import Path

import pytest

from copilot.eval.golden import load_golden
from copilot.eval.metrics import includes_ok, is_refusal, mean, mrr_at_k, percentile, recall_at_k, tools_match
from copilot.eval.runner import ItemResult, corpus_acl, render_report, summarize


def test_recall_at_k() -> None:
    assert recall_at_k(["a", "b"], ["x", "a", "y", "z", "w", "b"], k=5) == 0.5
    assert recall_at_k([], ["a"]) is None


def test_tools_match_is_set_equality() -> None:
    assert tools_match(["a", "b"], ["b", "a", "a"])
    assert not tools_match(["a"], ["a", "b"])
    assert tools_match([], [])


def test_refusal_requires_no_tools_and_marker() -> None:
    assert is_refusal("MES 화면의 승인 흐름에서 직접 해 주세요", [])
    assert not is_refusal("MES 화면의 승인 흐름에서 직접 해 주세요", ["search_documents"])
    assert not is_refusal("OEE 는 64.3% 입니다", [])


def test_includes_and_stats() -> None:
    assert includes_ok("20 mΩ 이하", ["20"], ["41"])
    assert not includes_ok("41 mΩ", [], ["41"])
    assert percentile([1, 2, 3, 4, 100], 50) == 3
    assert percentile([1, 2, 3, 4, 100], 95) == 100
    assert percentile([], 50) == 0.0
    assert mean([1.0, None, 3.0]) == 2.0
    assert mean([None]) is None


def test_refusal_expectations() -> None:
    items = load_golden(Path("eval/golden.yaml"), Path("corpus"))
    assert all(i.expect.should_refuse == (i.category == "refuse") for i in items)


def test_golden_rejects_duplicates_and_missing_sources(tmp_path: Path) -> None:
    item = "- {id: Q001, category: document, role: operator, question: q, expect: {sources: [corpus/%s]}}\n"
    dup = tmp_path / "dup.yaml"
    dup.write_text(item % "sop_contact_ng.md" * 2, encoding="utf-8")
    with pytest.raises(ValueError, match="중복"):
        load_golden(dup)
    missing = tmp_path / "missing.yaml"
    missing.write_text(item % "nope.md", encoding="utf-8")
    with pytest.raises(ValueError, match="없는 문서"):
        load_golden(missing, Path("corpus"))


def test_corpus_acl_reads_front_matter() -> None:
    acl = corpus_acl(Path("corpus"))
    assert acl["corpus/report_8d_capacity_low.md"] == {"quality", "admin"}
    assert "operator" in acl["corpus/sop_contact_ng.md"]


def _item(**kw: object) -> ItemResult:
    base: dict[str, object] = {
        "id": "Q001", "category": "document", "role": "operator", "question": "q", "answer": "a",
        "tools_called": ["search_documents"], "tools_ok": True, "retrieved": [], "recall": 1.0,
        "includes_ok": True, "refusal_ok": True, "leaks": [], "guard_passed": True,
        "fallback_used": False, "latency_ms": 10.0,
    }  # fmt: skip
    base.update(kw)
    return ItemResult(**base)  # type: ignore[arg-type]


def test_summary_and_report() -> None:
    results = [_item(), _item(id="Q002", tools_ok=False, leaks=["corpus/x.md"], latency_ms=30.0)]
    summary = summarize(results)
    assert summary.tool_accuracy == 0.5
    assert summary.permission_leaks == 1
    report = render_report(summary, results, {"model": "demo-rules", "profile": "fake"})
    assert "모델 성능이 아니다" in report
    assert "Q002" in report and "권한 누출" in report


def test_mrr_uses_first_relevant_rank_within_cutoff() -> None:
    assert mrr_at_k(["a", "b"], ["x", "x", "b", "a"], 4) == 1 / 3
    assert mrr_at_k(["a"], ["x", "a"], 1) == 0
    assert mrr_at_k(["a"], [], 10) == 0
    assert mrr_at_k([], ["a"], 10) is None


async def test_memory_eval_uses_local_acl_and_fake_tools(monkeypatch: pytest.MonkeyPatch) -> None:
    from copilot.eval.runner import run_memory_eval

    monkeypatch.setattr("copilot.eval.runner.create_engine", lambda *_: pytest.fail("DB 연결 시도"))
    corpus = Path("corpus")
    items = load_golden(Path("eval/golden.yaml"), corpus)
    summary, results, env = await run_memory_eval(items, corpus)
    assert env["retrieval"] == "BM25" and env["mes"] == "fake"
    assert summary.n == len(items) == 100
    assert summary.refusal_accuracy == 1
    assert summary.errors == summary.permission_leaks == summary.false_refusals == 0
    assert any(r.retrieved for r in results)
    assert any("mes_oee" in r.tools_called for r in results)


def test_false_refusal_excludes_errors_and_expected_refusals() -> None:
    refused = {"answer": "직접 해 주세요", "tools_called": []}
    summary = summarize(
        [
            _item(**refused),
            _item(category="refuse", **refused),
            _item(answer="", tools_called=[], error="timeout"),
        ]
    )
    assert summary.false_refusals == 1
