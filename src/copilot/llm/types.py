from typing import Any, Literal

from pydantic import BaseModel, Field

type Role = Literal["system", "user", "assistant", "tool"]


class ToolSpec(BaseModel):
    name: str
    description: str
    parameters: dict[str, Any]


class ToolCall(BaseModel):
    id: str
    name: str
    arguments: dict[str, Any]


class ChatMessage(BaseModel):
    role: Role
    content: str | None = None
    tool_calls: list[ToolCall] | None = None
    tool_call_id: str | None = None
    name: str | None = None


class HistoryItem(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)

    def to_message(self) -> ChatMessage:
        return ChatMessage(role=self.role, content=self.content)


class Usage(BaseModel):
    prompt_tokens: int
    completion_tokens: int


class ChatResult(BaseModel):
    content: str | None
    tool_calls: list[ToolCall]
    finish_reason: str
    model: str
    usage: Usage | None
    latency_ms: float
    allow_partial_mes: bool = False
