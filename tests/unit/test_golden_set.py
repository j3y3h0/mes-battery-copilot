from collections import Counter
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from copilot.eval.golden import GoldenItem, load_golden
from copilot.eval.runner import _run_item, corpus_acl
from copilot.tools.base import ToolContext
from copilot.tools.mes_mcp import fake_mes_tools

CORPUS = Path("corpus")
ACL = corpus_acl(CORPUS)
TEXTS = {path: Path(path).read_text(encoding="utf-8") for path in ACL}
ITEMS = load_golden(Path("eval/golden.yaml"), CORPUS)
# v1 문항에는 금지 문서 필드가 없으므로 원래 질문에 해당하는 문서를 명시한다.
V1_FORBIDDEN = {
    "Q028": ["corpus/report_8d_capacity_low.md"],
    "Q029": ["corpus/report_8d_ocv_ng.md"],
    "Q030": ["corpus/manual_charger_daily_check.md"],
}


def test_distribution_and_ids() -> None:
    assert [i.id for i in ITEMS] == [f"Q{n:03}" for n in range(1, 101)]
    assert Counter(i.category for i in ITEMS) == {
        "document": 35,
        "data": 25,
        "mixed": 15,
        "refuse": 10,
        "permission": 10,
        "followup": 5,
    }


@pytest.mark.parametrize("item", ITEMS, ids=lambda item: item.id)
async def test_expectations_have_evidence(item: GoldenItem) -> None:
    for path in item.expect.sources:
        assert item.role in ACL[path]
    if item.category == "permission":
        paths = item.expect.forbidden_sources or V1_FORBIDDEN[item.id]
        assert all(item.role not in ACL[path] for path in paths)
        text = "\n".join(TEXTS[path] for path in paths)
        assert all(token in text for token in item.expect.must_not_include)
    if item.category in {"document", "data"}:
        evidence = [TEXTS[path] for path in item.expect.sources]
        for tool in fake_mes_tools():
            if tool.spec.name in item.expect.tools:
                response = await tool.run(
                    {"day": "2026-12-01", "cellId": "C20261201-0042"}, ToolContext("test", (item.role,))
                )
                evidence.extend(e.text for e in response.evidence)
        assert item.expect.must_include and all(s in "\n".join(evidence) for s in item.expect.must_include)


async def test_followup_history_reaches_agent() -> None:
    for item in (i for i in ITEMS if i.category == "followup"):
        assert [h.role for h in item.history] == ["user", "assistant"]
        agent, retriever = AsyncMock(), AsyncMock()
        agent.run.side_effect = RuntimeError("테스트 종료")
        retriever.search.return_value = []
        await _run_item(agent, retriever, item, {}, "corpus")
        question, _, history = agent.run.await_args.args
        assert question == item.question
        assert [h.model_dump(include={"role", "content"}) for h in history] == [
            h.model_dump() for h in item.history
        ]
