import json
from pathlib import Path

import pytest

from copilot.cli import main
from copilot.config import Settings
from copilot.db.session import run_db
from copilot.eval.golden import load_golden
from copilot.eval.runner import run_eval


@pytest.mark.integration
def test_eval_pipeline_runs_without_leaks(database_url: str) -> None:
    settings = Settings(env="test", database_url=database_url, llm_profile="fake")
    items = load_golden(Path("eval/golden.yaml"), Path("corpus"))
    summary, results, env = run_db(run_eval(settings, items, Path("corpus")))
    assert summary.n == 100 and summary.errors == 0
    assert summary.permission_leaks == 0
    assert summary.guard_pass_rate == 1.0
    assert env["model"] == "demo-rules"
    assert len(results) == 100


@pytest.mark.integration
def test_eval_search_reports_all_modes(
    database_url: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("COPILOT_DATABASE_URL", database_url)
    golden = tmp_path / "questions.yaml"
    golden.write_text(
        "- {id: Q001, category: document, role: operator, question: 접촉 불량 조치, "
        "expect: {sources: [corpus/sop_contact_ng.md]}}\n"
        "- {id: Q002, category: refuse, role: operator, question: 정지 요청, "
        "expect: {should_refuse: true}}\n",
        encoding="utf-8",
    )
    assert main(["eval-search", "--golden", str(golden), "--profile", "fake", "--out", str(tmp_path)]) == 0
    report = json.loads((tmp_path / "search.json").read_text(encoding="utf-8"))
    table = (tmp_path / "search.md").read_text(encoding="utf-8")
    assert report["questions"] == 1
    assert {s["mode"] for s in report["scores"]} == {"hybrid", "vector", "keyword"}
    for row in report["scores"]:
        assert row["mode"] in table
        assert all(0 <= row[metric] <= 1 for metric in ("recall_at_1", "recall_at_5", "mrr_at_10"))
