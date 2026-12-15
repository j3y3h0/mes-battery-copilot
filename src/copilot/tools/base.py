"""도구 인터페이스와 레지스트리."""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol, Self

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from pydantic import AwareDatetime, BaseModel, model_validator

from copilot.llm.types import ToolSpec
from copilot.metrics import ChatMetrics
from copilot.tools.numbers import extract_numbers

logger = logging.getLogger(__name__)


class Evidence(BaseModel):
    id: str  # 예: "mes:defect_spike#0", "doc:1a2b3c4d"
    source: str  # 예: "GET /api/v1/insights/defects", "corpus/sop_contact_ng.md#3. 조치 순서"
    text: str  # 사람이 읽는 근거 문장 또는 값
    as_of: AwareDatetime | None = None  # MES 현황판 조회 시각 또는 품질 집계 종료 시각
    numbers: list[str] = []  # 근거에 들어 있는 숫자 토큰. 비워 두면 text 에서 뽑는다.

    @model_validator(mode="after")
    def fill_numbers(self) -> Self:
        if not self.numbers:
            self.numbers = extract_numbers(self.text)
        return self


class ToolResult(BaseModel):
    ok: bool
    content: str
    evidence: list[Evidence] = []
    error: str | None = None

    @classmethod
    def failure(cls, error: str) -> "ToolResult":
        return cls(ok=False, content=f"도구 오류: {error}", error=error)


@dataclass(frozen=True)
class ToolContext:
    user_id: str
    roles: tuple[str, ...]
    request_id: str = ""
    metrics: ChatMetrics | None = None


class Tool(Protocol):
    @property
    def spec(self) -> ToolSpec: ...
    @property
    def read_only(self) -> bool: ...
    async def run(self, args: dict[str, Any], ctx: ToolContext) -> ToolResult: ...


class ToolRegistryError(ValueError):
    pass


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}
        self._validators: dict[str, Draft202012Validator] = {}

    def register(self, tool: Tool) -> None:
        name = tool.spec.name
        if not tool.read_only:
            raise ToolRegistryError(f"조회 전용이 아닌 도구는 등록하지 않는다: {name}")
        if name in self._tools:
            raise ToolRegistryError(f"도구 이름 충돌: {name}")
        try:
            Draft202012Validator.check_schema(tool.spec.parameters)
        except SchemaError as exc:
            raise ToolRegistryError(f"{name}: 인자 스키마 오류 — {exc.message}") from exc
        self._tools[name] = tool
        self._validators[name] = Draft202012Validator(tool.spec.parameters)

    def __contains__(self, name: str) -> bool:
        return name in self._tools

    def names(self) -> list[str]:
        return sorted(self._tools)

    def specs(self) -> list[ToolSpec]:
        return [self._tools[n].spec for n in self.names()]

    async def run(self, name: str, args: dict[str, Any], ctx: ToolContext) -> ToolResult:
        """예외를 던지지 않는다. 모르는 도구·인자 오류·실행 오류는 ok=False 로 돌려 모델이 고치게 한다."""
        tool = self._tools.get(name)
        if tool is None:
            return ToolResult.failure(f"없는 도구: {name}. 쓸 수 있는 도구: {', '.join(self.names())}")
        errors = sorted(self._validators[name].iter_errors(args), key=lambda e: list(e.path))
        if errors:
            detail = "; ".join(f"{'/'.join(map(str, e.path)) or '(전체)'}: {e.message}" for e in errors)
            return ToolResult.failure(f"인자 오류 — {detail}")
        try:
            return await tool.run(args, ctx)
        except Exception as exc:  # 도구 하나의 실패가 대화 전체를 깨지 않게
            logger.warning("도구 실행 실패 %s: %s", name, exc)
            return ToolResult.failure(f"{type(exc).__name__}: {exc}")


def collect_evidence(results: Sequence[ToolResult]) -> list[Evidence]:
    seen: dict[str, Evidence] = {}
    for result in results:
        for item in result.evidence:
            seen.setdefault(item.id, item)
    return list(seen.values())
