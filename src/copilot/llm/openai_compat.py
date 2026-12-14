import asyncio
import json
import re
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from time import perf_counter
from typing import Any
from uuid import uuid4

from openai import APIConnectionError, APIError, APITimeoutError, AsyncOpenAI

from copilot.llm.base import LLMError, LLMTimeout, LLMUnavailable, ToolCallParseError
from copilot.llm.types import ChatMessage, ChatResult, ToolCall, ToolSpec, Usage


async def request[T](operation: Callable[[], Awaitable[T]]) -> T:
    for attempt in range(2):
        try:
            return await operation()
        except APIConnectionError as exc:
            if attempt:
                error = LLMTimeout if isinstance(exc, APITimeoutError) else LLMUnavailable
                raise error("모델 서버 연결 실패") from exc
            await asyncio.sleep(0.05)
        except APIError as exc:
            raise LLMUnavailable("모델 서버 요청 실패") from exc
    raise AssertionError("요청 재시도 종료")


def payload(
    messages: Sequence[ChatMessage], model: str, temperature: float, max_tokens: int | None
) -> dict[str, Any]:
    wire = []
    for msg in messages:
        item = msg.model_dump(exclude_none=True, exclude={"tool_calls"})
        if msg.tool_calls:
            item["tool_calls"] = [
                {
                    "id": c.id,
                    "type": "function",
                    "function": {"name": c.name, "arguments": json.dumps(c.arguments)},
                }
                for c in msg.tool_calls
            ]
        wire.append(item)
    result: dict[str, Any] = {"messages": wire, "model": model, "temperature": temperature}
    if max_tokens is not None:
        result["max_tokens"] = max_tokens
    return result


def parse_arguments(raw: str) -> dict[str, Any]:
    try:
        obj = json.loads(raw)
    except ValueError as exc:
        raise ToolCallParseError("도구 인자가 JSON이 아닙니다") from exc
    if not isinstance(obj, dict):
        raise ToolCallParseError("도구 인자는 객체여야 합니다")
    return obj


def fallback_call(content: str) -> ToolCall | None:
    match = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", content.strip(), re.S)
    try:
        obj = json.loads(match[1] if match else content)
    except ValueError:
        return None
    if isinstance(obj, dict) and isinstance(obj.get("name"), str) and isinstance(obj.get("arguments"), dict):
        return ToolCall(id=uuid4().hex, name=obj["name"], arguments=obj["arguments"])
    return None


class OpenAICompatClient:
    def __init__(
        self, base_url: str, api_key: str, model: str, timeout_s: float, tool_call_fallback: bool
    ) -> None:
        self.sdk = AsyncOpenAI(base_url=base_url, api_key=api_key, timeout=timeout_s, max_retries=0)
        self.model = model
        self.fallback = tool_call_fallback

    async def chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        tools: Sequence[ToolSpec] | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> ChatResult:
        start = perf_counter()
        body = payload(messages, self.model, temperature, max_tokens)
        if tools:
            body["tools"] = [{"type": "function", "function": t.model_dump()} for t in tools]
        reply = await request(lambda: self.sdk.chat.completions.create(**body, stream=False))
        choice = reply.choices[0]
        content = choice.message.content
        calls = [
            ToolCall(id=t.id, name=t.function.name, arguments=parse_arguments(t.function.arguments))
            for t in choice.message.tool_calls or []
            if t.type == "function"
        ]
        if not calls and content and self.fallback and (call := fallback_call(content)):
            calls.append(call)
            content = None
        return ChatResult(
            content=content,
            tool_calls=calls,
            finish_reason=choice.finish_reason,
            model=reply.model,
            usage=Usage(**reply.usage.model_dump()) if reply.usage else None,
            latency_ms=(perf_counter() - start) * 1000,
        )

    async def stream(
        self, messages: Sequence[ChatMessage], *, temperature: float = 0.0, max_tokens: int | None = None
    ) -> AsyncIterator[str]:
        body = payload(messages, self.model, temperature, max_tokens)
        stream = await request(lambda: self.sdk.chat.completions.create(**body, stream=True))
        async with stream:
            async for chunk in stream:
                if chunk.choices and (content := chunk.choices[0].delta.content):
                    yield content

    async def health(self) -> bool:
        try:
            await request(self.sdk.models.list)
        except LLMError:
            return False
        return True

    async def close(self) -> None:
        await self.sdk.close()
