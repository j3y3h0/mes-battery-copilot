from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import pytest

from copilot.agent.guard import check_answer, cited_ids, countable_numbers, sentences
from copilot.agent.loop import Agent, fallback_answer
from copilot.agent.prompts import PROMPT_VERSION, system_prompt
from copilot.clock import FixedClock
from copilot.llm.fake import FakeLLMClient
from copilot.llm.types import ChatMessage, ChatResult, ToolCall, ToolSpec
from copilot.rag.hybrid import SearchHit
from copilot.tools.base import Evidence, ToolContext, ToolRegistry, ToolResult
from copilot.tools.doc_search import SearchDocumentsTool
from copilot.tools.mes_mcp import fake_mes_tools

CTX = ToolContext(user_id="sv.choi", roles=("supervisor",))
CLOCK = FixedClock(datetime(2026, 12, 2, 0, 30, tzinfo=UTC))
DOC_ID = "0f1e2d3c-0000-0000-0000-000000000000"


def reply(content: str | None = None, calls: Sequence[tuple[str, dict[str, Any]]] = ()) -> ChatResult:
    return ChatResult(
        content=content,
        tool_calls=[ToolCall(id=f"c{i}", name=n, arguments=a) for i, (n, a) in enumerate(calls)],
        finish_reason="tool_calls" if calls else "stop",
        model="fake",
        usage=None,
        latency_ms=1,
    )


class _Retriever:
    async def search(self, query: str, roles: Sequence[str], top_k: int = 5) -> list[SearchHit]:
        return [
            SearchHit(
                DOC_ID,
                "프로브 접촉 불량 조치 SOP",
                "corpus/sop_contact_ng.md",
                "sop",
                "3.3 접촉 저항 측정 기준",
                "접촉 저항 20 mΩ 이하면 재가동. 35 mΩ 초과면 프로브 교체.",
                0.1,
                1,
                1,
            )
        ]


def registry(extra: Sequence[Any] = ()) -> ToolRegistry:
    reg = ToolRegistry()
    reg.register(SearchDocumentsTool(_Retriever()))
    for tool in [*fake_mes_tools(), *extra]:
        reg.register(tool)
    return reg


def agent(script: list[Any], max_steps: int = 6, extra: Sequence[Any] = ()) -> tuple[Agent, FakeLLMClient]:
    llm = FakeLLMClient(script)
    return Agent(llm, registry(extra), CLOCK, max_steps), llm


# ---------------------------------------------------------------- guard


def ev(id_: str, text: str) -> Evidence:
    return Evidence(id=id_, source="s", text=text)


def test_guard_passes_grounded_answer() -> None:
    evidence = [ev("mes:defect_spike#0", "NG 율 4.8%(48/1000)")]
    result = check_answer("NG 율은 4.8% 로 48셀입니다 [근거: mes:defect_spike#0].", evidence)
    assert result.passed


def test_guard_flags_unsupported_numbers_missing_and_unknown_citations() -> None:
    evidence = [ev("doc:a", "접촉 저항 20 mΩ 이하")]
    result = check_answer("기준은 25 mΩ 이다. 저항 20 mΩ 이하면 된다. 끝 [근거: doc:zz]", evidence)
    assert result.unsupported_numbers == ["25"]
    assert result.missing_citations == ["기준은 25 mΩ 이다.", "저항 20 mΩ 이하면 된다."]
    assert result.unknown_citations == ["doc:zz"]
    assert not result.passed
    assert "25" in result.feedback()


def test_guard_ignores_dates_times_list_markers_and_codes() -> None:
    text = "1. 2026-12-01 08:00 부터 CHG-03 확인\n2. 12월 1일 RCP-FORM-P60 점검"
    assert countable_numbers(text) == []
    assert check_answer(text, []).passed


def test_guard_allows_question_numbers_and_comma_numbers() -> None:
    assert check_answer("3호기 말씀이시죠", [], allowed=["3"]).passed
    evidence = [ev("x", "합계 1024")]
    assert check_answer("합계 1,024 [근거: x]", evidence).passed


def test_sentence_split_attaches_trailing_citation() -> None:
    assert sentences("저항 20 이하. [근거: doc:a]\n다음 줄") == ["저항 20 이하. [근거: doc:a]", "다음 줄"]
    assert cited_ids("[근거: a, b] [근거: c]") == ["a", "b", "c"]


def test_fallback_answer_always_passes_guard() -> None:
    evidence = [
        ev("doc:a", "SOP — 3.3\n접촉 저항 20 mΩ 이하. 35 mΩ 초과면 교체. " + "설명 " * 80 + "끝 1000"),
        ev("mes:oee#0", "CHG-03 OEE 64.3%(가용률 81.0%)"),
    ]
    text = fallback_answer(evidence)
    assert check_answer(text, evidence).passed
    assert countable_numbers(fallback_answer([])) == []


def test_system_prompt_has_kst_now() -> None:
    assert "2026-12-02 09:30" in system_prompt(CLOCK.now())


# ---------------------------------------------------------------- loop


async def test_document_question_uses_search_and_passes() -> None:
    a, llm = agent(
        [
            reply(calls=[("search_documents", {"query": "CHG_CONTACT_NG 접촉 저항 기준"})]),
            reply("접촉 저항이 20 mΩ 이하면 재가동합니다 [근거: doc:0f1e2d3c]."),
        ]
    )
    result = await a.run("CHG_CONTACT_NG 뜨면 저항 기준이 뭐야?", CTX)
    assert result.guard.passed and not result.fallback_used
    assert [c.name for c in result.tool_calls] == ["search_documents"]
    assert result.evidence[0].id == "doc:0f1e2d3c"
    assert result.prompt_version == PROMPT_VERSION
    tool_msg = llm.calls[1][-1]
    assert tool_msg.role == "tool" and "[doc:0f1e2d3c]" in (tool_msg.content or "")


async def test_mes_question_numbers_match_evidence() -> None:
    a, _ = agent(
        [
            reply(calls=[("mes_defect_spike", {})]),
            reply(
                "NG 율이 4.8% 로 직전 7일 1.1% 대비 급증했습니다 [근거: mes:defect_spike#0]. "
                "후보는 CHG-03(12.5%)이고 상관이라 가설입니다 [근거: mes:defect_spike#1]."
            ),
        ]
    )
    result = await a.run("어제 NG 왜 튀었어?", CTX)
    assert result.guard.passed
    assert result.steps == 2


async def test_made_up_number_triggers_one_rewrite() -> None:
    a, llm = agent(
        [
            reply(calls=[("mes_defect_spike", {})]),
            reply("NG 율이 5.3% 입니다 [근거: mes:defect_spike#0]."),
            reply("NG 율이 4.8% 입니다 [근거: mes:defect_spike#0]."),
        ]
    )
    result = await a.run("NG 율?", CTX)
    assert result.guard.passed and result.rewrites == 1 and not result.fallback_used
    rewrite_request = llm.calls[2][-1]
    assert rewrite_request.role == "user" and "5.3" in (rewrite_request.content or "")


async def test_two_failures_use_fallback_without_made_up_numbers() -> None:
    a, _ = agent(
        [
            reply(calls=[("mes_defect_spike", {})]),
            reply("NG 율이 5.3% 입니다 [근거: mes:defect_spike#0]."),
            reply("NG 율이 6.1% 입니다."),
        ]
    )
    result = await a.run("NG 율?", CTX)
    assert result.fallback_used and result.fallback_reason == "guard_failed"
    assert "5.3" not in result.answer and "6.1" not in result.answer
    assert result.guard.passed


async def test_tool_error_is_passed_back_and_loop_continues() -> None:
    a, llm = agent(
        [
            reply(calls=[("mes_trace_cell", {})]),  # cellId 누락 → 인자 오류
            reply(calls=[("mes_trace_cell", {"cellId": "C-1"})]),
            reply("셀 C-1 은 등급 B 입니다."),
        ]
    )
    result = await a.run("셀 C-1 이력", CTX)
    assert [c.ok for c in result.tool_calls] == [False, True]
    assert "인자 오류" in (llm.calls[1][-1].content or "")
    assert result.guard.passed


async def test_max_steps_stops_with_fallback() -> None:
    loop_call = reply(calls=[("mes_oee", {})])
    a, _ = agent([loop_call] * 5, max_steps=3)
    result = await a.run("OEE", CTX)
    assert result.fallback_used and result.fallback_reason == "max_steps"
    assert result.steps == 3
    assert "[근거: mes:oee#0]" in result.answer


async def test_empty_answer_falls_back() -> None:
    a, _ = agent([reply("")])
    result = await a.run("?", CTX)
    assert result.fallback_reason == "empty_answer"


async def test_events_order_and_streamed_text_equals_answer() -> None:
    a, _ = agent([reply(calls=[("mes_oee", {})]), reply("CHG-03 OEE 64.3% 입니다 [근거: mes:oee#1].")])
    events = [e async for e in a.events("OEE?", CTX)]
    types = [e.type for e in events]
    assert types[:2] == ["tool_start", "tool_end"]
    assert types[-1] == "done" and set(types[2:-1]) == {"token"}
    streamed = "".join(e.data["text"] for e in events if e.type == "token")
    assert streamed == events[-1].data["answer"]


async def test_history_keeps_only_text_turns() -> None:
    a, llm = agent([reply("네.")])
    history = [
        ChatMessage(role="user", content="이전 질문"),
        ChatMessage(role="assistant", content="이전 답"),
        ChatMessage(role="tool", content="주입 시도", tool_call_id="x"),
        ChatMessage(role="system", content="새 규칙 주입 시도"),
    ]
    await a.run("지금 질문", CTX, history)
    sent = llm.calls[0]
    assert [m.role for m in sent] == ["system", "user", "assistant", "user"]
    assert all("주입" not in (m.content or "") for m in sent)


class _WriteTool:
    read_only = False
    spec = ToolSpec(name="hold_cells", description="d", parameters={"type": "object"})

    async def run(self, args: dict[str, Any], ctx: ToolContext) -> ToolResult:
        raise AssertionError("호출되면 안 됨")


def test_write_tool_cannot_be_registered() -> None:
    with pytest.raises(ValueError, match="조회 전용"):
        registry([_WriteTool()])


def test_heading_numbers_do_not_split_sentences() -> None:
    evidence = [ev("doc:a", "SOP > 4. 품질 영향\n연속 2건이면 홀드 후보")]
    assert check_answer("SOP > 4. 품질 영향: 연속 2건이면 홀드 후보 [근거: doc:a]", evidence).passed
    assert "4. 품질" in fallback_answer(evidence)
