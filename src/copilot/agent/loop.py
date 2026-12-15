"""얇은 툴콜 루프(ADR-003·ADR-009).

1) 질문 → 모델(도구 목록 포함) 2) 툴콜이면 실행하고 근거를 모은 뒤 반복 3) 글 답이 오면 근거 검사
4) 실패하면 한 번만 고쳐 쓰게 요청 5) 그래도 실패하거나 단계를 넘기면 근거만으로 만든 대체 답을 돌려준다.
틀린 숫자가 사용자에게 나가지 않는 것이 목표다.
그래서 '스트리밍'은 검사를 통과한 최종 답을 나눠 보내는 것이다.
"""

import logging
import re
from collections.abc import AsyncIterator, Sequence
from time import perf_counter
from typing import Any, Literal

from pydantic import BaseModel

from copilot.agent.guard import GuardResult, check_answer
from copilot.agent.prompts import PROMPT_VERSION, system_prompt
from copilot.clock import Clock
from copilot.llm.base import LLMClient
from copilot.llm.types import ChatMessage, ToolCall
from copilot.tools.base import Evidence, ToolContext, ToolRegistry
from copilot.tools.numbers import extract_numbers

logger = logging.getLogger(__name__)
MAX_TOOL_CONTENT = 4000
STREAM_PIECE = 24
FALLBACK_CHARS = 220


class MesQueryError(Exception):
    """MES 장애를 근거 없음으로 오인하지 않도록 답변 생성을 중단한다."""


class ToolCallRecord(BaseModel):
    name: str
    arguments: dict[str, Any]
    ok: bool
    ms: float
    error: str | None = None


class AgentResult(BaseModel):
    answer: str
    evidence: list[Evidence]
    tool_calls: list[ToolCallRecord]
    guard: GuardResult
    steps: int
    rewrites: int
    fallback_used: bool
    fallback_reason: str | None = None
    prompt_version: str
    model: str


class AgentEvent(BaseModel):
    type: Literal["tool_start", "tool_end", "token", "done"]
    data: dict[str, Any]


def fallback_answer(evidence: Sequence[Evidence], limit: int = 5) -> str:
    """근거만으로 만든 답. 근거 문장을 그대로 옮기므로 숫자 검사를 항상 통과한다."""
    if not evidence:
        return "확인할 수 있는 근거를 찾지 못했습니다. 설비 ID·알람 코드·기간을 넣어 다시 물어봐 주세요."
    lines = ["모델 답이 근거 검사를 통과하지 못해, 확인된 근거만 보여드립니다."]
    for item in evidence[:limit]:
        text = " ".join(item.text.split())
        if len(text) > FALLBACK_CHARS:  # 숫자 중간에서 자르지 않게 공백에서 자른다
            text = text[: text.rfind(" ", 0, FALLBACK_CHARS)] + " …"
        # 한 줄 = 한 문장이 되도록 문장 끝 표시를 바꿔 인용이 줄 전체에 걸리게 한다.
        text = re.sub(r"(?<!\d)[.!?。](?=\s)", ";", text)
        lines.append(f"- {text} [근거: {item.id}]")
    return "\n".join(lines)


class Agent:
    def __init__(self, llm: LLMClient, registry: ToolRegistry, clock: Clock, max_steps: int = 6) -> None:
        self.llm = llm
        self.registry = registry
        self.clock = clock
        self.max_steps = max_steps

    async def run(self, question: str, ctx: ToolContext, history: Sequence[ChatMessage] = ()) -> AgentResult:
        async for event in self.events(question, ctx, history):
            if event.type == "done":
                return AgentResult.model_validate(event.data)
        raise AssertionError("done 이벤트 없이 끝남")

    async def events(
        self, question: str, ctx: ToolContext, history: Sequence[ChatMessage] = ()
    ) -> AsyncIterator[AgentEvent]:
        messages = [
            ChatMessage(role="system", content=system_prompt(self.clock.now())),
            *[m for m in history if m.role in ("user", "assistant") and m.content],
            ChatMessage(role="user", content=question),
        ]
        evidence: dict[str, Evidence] = {}
        records: list[ToolCallRecord] = []
        allowed = extract_numbers(question)
        steps = rewrites = 0
        answer: str | None = None
        guard = GuardResult(passed=False)
        reason: str | None = None
        model = self.llm.model

        while True:
            if steps >= self.max_steps:
                reason = "max_steps"
                break
            steps += 1
            tools = self.registry.specs() if rewrites == 0 else None
            reply = await self.llm.chat(messages, tools=tools)
            if ctx.metrics and reply.usage:
                ctx.metrics.usage(reply.usage)
            model = reply.model
            if reply.tool_calls and tools:
                messages.append(
                    ChatMessage(role="assistant", content=reply.content, tool_calls=reply.tool_calls)
                )
                unavailable = False
                for call in reply.tool_calls:
                    yield AgentEvent(type="tool_start", data={"name": call.name, "arguments": call.arguments})
                    record, content = await self._run_tool(call, ctx, evidence)
                    records.append(record)
                    if ctx.metrics:
                        name = call.name if call.name in self.registry else "unknown"
                        ctx.metrics.tools[name, record.ok] += 1
                    yield AgentEvent(type="tool_end", data=record.model_dump())
                    if record.error == "mes_service_auth":
                        raise MesQueryError(record.error)
                    if record.error == "mes_unavailable":
                        if not reply.allow_partial_mes:
                            raise MesQueryError(record.error)
                        unavailable = True
                    messages.append(
                        ChatMessage(role="tool", tool_call_id=call.id, name=call.name, content=content)
                    )
                if unavailable and not evidence:
                    raise MesQueryError("mes_unavailable")
                continue
            answer = (reply.content or "").strip()
            if not answer:
                reason = "empty_answer"
                break
            guard = check_answer(answer, list(evidence.values()), allowed)
            if guard.passed:
                break
            if ctx.metrics:
                for failure in ("unsupported_numbers", "missing_citations", "unknown_citations"):
                    if getattr(guard, failure):
                        ctx.metrics.guards[failure] += 1
            if rewrites >= 1:
                reason = "guard_failed"
                break
            rewrites += 1
            logger.info("근거 검사 실패, 다시 쓰기 요청: %s", guard.feedback())
            messages.append(ChatMessage(role="assistant", content=answer))
            messages.append(
                ChatMessage(
                    role="user",
                    content=(
                        f"근거 검사 실패 — {guard.feedback()}. 도구 결과에 있는 숫자만 그대로 쓰고, "
                        "숫자가 있는 문장마다 [근거: ID] 를 달아 답을 다시 써라. 근거가 없는 내용은 빼라."
                    ),
                )
            )

        items = list(evidence.values())
        if reason is not None:
            answer = fallback_answer(items)
            guard = check_answer(answer, items, allowed)
        assert answer is not None
        for i in range(0, len(answer), STREAM_PIECE):
            yield AgentEvent(type="token", data={"text": answer[i : i + STREAM_PIECE]})
        result = AgentResult(
            answer=answer,
            evidence=items,
            tool_calls=records,
            guard=guard,
            steps=steps,
            rewrites=rewrites,
            fallback_used=reason is not None,
            fallback_reason=reason,
            prompt_version=PROMPT_VERSION,
            model=model,
        )
        yield AgentEvent(type="done", data=result.model_dump())

    async def _run_tool(
        self, call: ToolCall, ctx: ToolContext, evidence: dict[str, Evidence]
    ) -> tuple[ToolCallRecord, str]:
        start = perf_counter()
        result = await self.registry.run(call.name, call.arguments, ctx)
        ms = (perf_counter() - start) * 1000
        for item in result.evidence:
            evidence.setdefault(item.id, item)
        content = result.content
        if len(content) > MAX_TOOL_CONTENT:
            content = content[:MAX_TOOL_CONTENT] + "\n…(잘림)"
        record = ToolCallRecord(
            name=call.name, arguments=call.arguments, ok=result.ok, ms=ms, error=result.error
        )
        return record, content
