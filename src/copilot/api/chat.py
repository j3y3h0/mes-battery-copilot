"""POST /v1/chat(일반·SSE), GET /v1/audit(admin)."""

import json
from collections.abc import AsyncIterator
from time import perf_counter
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from copilot.agent.loop import Agent, AgentResult, MesQueryError
from copilot.api.auth import Principal, get_principal, require_role
from copilot.audit import AuditRecord, AuditSink, safe_write
from copilot.llm.base import LLMError, LLMTimeout
from copilot.llm.types import HistoryItem
from copilot.logging import request_id
from copilot.tools.base import ToolContext

router = APIRouter(prefix="/v1", tags=["chat"])
MAX_QUESTION = 2000


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION)
    history: list[HistoryItem] = Field(default=[], max_length=20)
    stream: bool = False


def _response(result: AgentResult) -> dict[str, Any]:
    return {
        "answer": result.answer,
        "evidence": [
            e.model_dump(mode="json", include={"id", "source", "text", "as_of"}, exclude_none=True)
            for e in result.evidence
        ],
        "tool_calls": [{"name": c.name, "ok": c.ok, "ms": round(c.ms, 1)} for c in result.tool_calls],
        "guard": result.guard.model_dump(),
        "fallback_used": result.fallback_used,
        "fallback_reason": result.fallback_reason,
        "request_id": request_id.get(),
        "model": result.model,
        "prompt_version": result.prompt_version,
    }


async def _audit(
    request: Request, principal: Principal, question: str, result: AgentResult, ms: float
) -> None:
    record = AuditRecord(
        at=request.app.state.clock.now(),
        user_id=principal.user_id,
        roles=list(principal.roles),
        question=question,
        answer=result.answer,
        tool_calls=[c.model_dump() for c in result.tool_calls],
        evidence_ids=[e.id for e in result.evidence],
        guard_result={**result.guard.model_dump(), "fallback_reason": result.fallback_reason},
        llm_profile=request.app.state.settings.llm_profile,
        llm_model=result.model,
        latency_ms=ms,
    )
    await safe_write(request.app.state.audit, record)


def _http_error(exc: LLMError | MesQueryError) -> HTTPException:
    if isinstance(exc, MesQueryError):
        return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    if isinstance(exc, LLMTimeout):
        return HTTPException(status.HTTP_504_GATEWAY_TIMEOUT, detail="llm_timeout")
    return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail="llm_unavailable")


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/chat", response_model=None)
async def chat(
    body: ChatRequest, request: Request, principal: Annotated[Principal, Depends(get_principal)]
) -> dict[str, Any] | StreamingResponse:
    agent: Agent = request.app.state.agent
    ctx = ToolContext(
        user_id=principal.user_id,
        roles=principal.roles,
        request_id=request_id.get(),
        metrics=request.app.state.metrics,
    )
    history = [h.to_message() for h in body.history]
    start = perf_counter()

    def record(outcome: str) -> None:
        if ctx.metrics:
            ctx.metrics.observe(ctx.roles, outcome, perf_counter() - start)

    if not body.stream:
        outcome = "error"
        try:
            result = await agent.run(body.question, ctx, history)
            await _audit(request, principal, body.question, result, (perf_counter() - start) * 1000)
            outcome = "fallback" if result.fallback_used else "success"
            return _response(result)
        except (LLMError, MesQueryError) as exc:
            raise _http_error(exc) from exc
        finally:
            record(outcome)

    async def events() -> AsyncIterator[str]:
        outcome = "error"
        try:
            async for event in agent.events(body.question, ctx, history):
                if event.type == "done":
                    result = AgentResult.model_validate(event.data)
                    await _audit(request, principal, body.question, result, (perf_counter() - start) * 1000)
                    final = _sse("done", _response(result))
                    outcome = "fallback" if result.fallback_used else "success"
                    break
                yield _sse(event.type, event.data)
            else:
                raise AssertionError("done 이벤트 없이 끝남")
        except (LLMError, MesQueryError) as exc:
            final = _sse("error", {"error": _http_error(exc).detail})
        finally:
            record(outcome)
        yield final

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@router.get("/audit")
async def audit(
    request: Request,
    _: Annotated[Principal, Depends(require_role("admin"))],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[dict[str, Any]]:
    sink: AuditSink = request.app.state.audit
    return [r.model_dump(mode="json") for r in await sink.recent(limit)]
