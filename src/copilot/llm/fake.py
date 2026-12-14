from collections import deque
from collections.abc import AsyncIterator, Callable, Sequence

from copilot.llm.base import LLMUnavailable
from copilot.llm.types import ChatMessage, ChatResult, ToolSpec

type Reply = ChatResult | Callable[[Sequence[ChatMessage]], ChatResult]


class FakeLLMClient:
    model = "fake"

    def __init__(self, script: list[Reply]) -> None:
        self.script = deque(script)
        self.calls: list[list[ChatMessage]] = []

    async def chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        tools: Sequence[ToolSpec] | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> ChatResult:
        self.calls.append(list(messages))
        if not self.script:
            raise LLMUnavailable("가짜 응답 스크립트 소진")
        reply = self.script.popleft()
        return reply(messages) if callable(reply) else reply

    async def stream(
        self, messages: Sequence[ChatMessage], *, temperature: float = 0.0, max_tokens: int | None = None
    ) -> AsyncIterator[str]:
        content = (await self.chat(messages)).content or ""
        for i in range(0, len(content), 4):
            yield content[i : i + 4]

    async def health(self) -> bool:
        return True

    async def close(self) -> None:
        pass
