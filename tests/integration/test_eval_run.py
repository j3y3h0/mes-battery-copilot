from pathlib import Path

import pytest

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
