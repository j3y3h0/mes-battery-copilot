from collections.abc import AsyncIterator, Sequence
from typing import Protocol

from copilot.llm.types import ChatMessage, ChatResult, ToolSpec


class LLMError(Exception):
    pass


class LLMTimeout(LLMError):
    pass


class LLMUnavailable(LLMError):
    pass


class ToolCallParseError(LLMError):
    pass


class LLMClient(Protocol):
    model: str

    async def chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        tools: Sequence[ToolSpec] | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> ChatResult: ...
    def stream(
        self, messages: Sequence[ChatMessage], *, temperature: float = 0.0, max_tokens: int | None = None
    ) -> AsyncIterator[str]: ...
    async def health(self) -> bool: ...
    async def close(self) -> None: ...
