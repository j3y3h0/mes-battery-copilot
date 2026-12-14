from typing import Any, Literal

from pydantic import BaseModel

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
