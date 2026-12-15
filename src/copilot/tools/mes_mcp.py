"""MES 조회 도구. 실제로는 MES 저장소의 `Mes.Mcp`(stdio MCP 서버, 조회 전용 도구 7개)에 붙는다(ADR-008).

- 도구 목록·인자 스키마는 MCP `list_tools` 결과를 그대로 쓴다(하드코딩하지 않는다).
- `readOnlyHint` 가 참인 도구만 등록한다. 쓰기 도구는 서버가 내놓아도 에이전트에 주지 않는다.
- MES 응답(`McpAnswer` JSON)의 문장·근거를 `Evidence` 로 옮긴다. 숫자를 새로 만들지 않는다.
- CI·개발에는 .NET·MES 가 없으므로 같은 응답 형식의 가짜 도구(`fake_mes_tools`)가 기본이다.
"""

import asyncio
import json
import logging
import os
from contextlib import AsyncExitStack
from datetime import datetime
from typing import Any

import mcp_types
from mcp import Client
from mcp.client.stdio import StdioServerParameters
from mcp.server.mcpserver import MCPServer

from copilot.config import Settings
from copilot.llm.types import ToolSpec
from copilot.tools.base import Evidence, Tool, ToolContext, ToolResult

logger = logging.getLogger(__name__)
PREFIX = "mes_"
FORWARDED_ENV = ("MES_API_URL", "MES_MCP_TOKEN")


def parse_mes_answer(tool: str, text: str) -> tuple[str, list[Evidence]]:
    """MES `McpAnswer` JSON → (모델에게 줄 본문, 근거). 형식을 모르면 본문 전체를 근거 하나로."""
    try:
        answer = json.loads(text)
        sentences = answer["sentences"]
        source = str(answer.get("source", f"mes.{tool}"))
    except (ValueError, KeyError, TypeError):
        item = Evidence(id=f"mes:{tool}#0", source=f"mes.{tool}", text=text)
        return f"[{item.id}] {text}", [item]
    as_of = None
    if tool in {"equipment_status", "defect_spike"} and answer.get("asOf") is not None:
        raw = answer["asOf"]
        if not isinstance(raw, str):
            raise ValueError("MES 근거 시각 형식 오류")
        as_of = datetime.fromisoformat(raw)
        if as_of.tzinfo is None:
            raise ValueError("MES 근거 시각에 시간대가 없습니다")
    evidence = []
    for i, sentence in enumerate(sentences):
        pairs = ", ".join(f"{e['key']}={e['value']}" for e in sentence.get("evidence", []))
        text = f"{sentence['text']} (근거: {pairs})" if pairs else sentence["text"]
        evidence.append(Evidence(id=f"mes:{tool}#{i}", source=source, text=text, as_of=as_of))
    lines = [f"[{e.id}] {e.text}" for e in evidence] or ["(해당 기간 결과 없음)"]
    if caution := answer.get("caution"):
        lines.append(f"주의: {caution}")
    return "\n".join(lines), evidence


class MesConnection:
    """정상 연결을 공유하고, 전송 실패 후에는 다음 요청부터 독립 연결로 조회한다."""

    def __init__(self, server: StdioServerParameters | MCPServer, client: Client) -> None:
        self.server = server
        self.shared: Client | None = client

    async def call(self, name: str, args: dict[str, Any]) -> mcp_types.CallToolResult:
        if self.shared is not None:
            try:
                return await self.shared.call_tool(name, args)
            except Exception:
                # 다른 태스크가 연 연결을 여기서 닫지 않는다. 수명 종료는 앱의 스택이 담당한다.
                self.shared = None
                raise
        async with Client(self.server, read_timeout_seconds=30, mode="legacy") as client:
            listing = await client.list_tools()
            if not any(
                item.name == name and item.annotations and item.annotations.read_only_hint is True
                for item in listing.tools
            ):
                raise RuntimeError("재연결된 서버에 읽기 전용 도구가 없습니다")
            return await client.call_tool(name, args)


class McpToolAdapter:
    """MCP 서버 도구 하나를 에이전트 도구로 감싼다."""

    def __init__(self, client: MesConnection, tool: mcp_types.Tool) -> None:
        self.client = client
        self.remote_name = tool.name
        hint = tool.annotations.read_only_hint if tool.annotations else None
        self.read_only = hint is True
        self.spec = ToolSpec(
            name=f"{PREFIX}{tool.name}",
            description=tool.description or tool.name,
            parameters=dict(tool.input_schema),
        )

    async def run(self, args: dict[str, Any], ctx: ToolContext) -> ToolResult:
        try:
            async with asyncio.timeout(30):
                result = await self.client.call(self.remote_name, args)
            text = "\n".join(c.text for c in result.content if isinstance(c, mcp_types.TextContent))
            if result.is_error:
                if "equipment_not_found:" in text:
                    return ToolResult.failure("현황판에 없는 설비입니다")
                if "MES API 401 " in text or "MES API 403 " in text:
                    return ToolResult.failure("mes_service_auth")
                if any(code in text for code in ("MES API 400 ", "MES API 404 ", "MES API 422 ")):
                    return ToolResult.failure("MES 조회 대상 또는 입력 조건을 확인하세요")
                return ToolResult.failure("mes_unavailable")
            payload = json.loads(text)
            if payload["tool"] != self.remote_name or not isinstance(payload["sentences"], list):
                return ToolResult.failure("mes_unavailable")
            content, evidence = parse_mes_answer(self.remote_name, text)
            return ToolResult(ok=True, content=content, evidence=evidence)
        except Exception as exc:
            logger.warning("MES 조회 실패 %s (%s)", self.remote_name, type(exc).__name__)
            return ToolResult.failure("mes_unavailable")


async def connect_mcp_tools(stack: AsyncExitStack, server: StdioServerParameters | MCPServer) -> list[Tool]:
    """MCP 서버에 연결해 조회 전용 도구만 돌려준다. 연결은 stack 이 닫힐 때 정리된다."""
    client = await stack.enter_async_context(Client(server, read_timeout_seconds=30, mode="legacy"))
    listing = await client.list_tools()
    connection = MesConnection(server, client)
    tools: list[Tool] = []
    for item in listing.tools:
        adapter = McpToolAdapter(connection, item)
        if not adapter.read_only:
            logger.warning("readOnlyHint 가 없는 MCP 도구는 등록하지 않음: %s", item.name)
            continue
        tools.append(adapter)
    return tools


async def mes_tools(settings: Settings, stack: AsyncExitStack) -> list[Tool]:
    if not settings.mes_mcp_enabled:
        return list(fake_mes_tools())
    env = {k: os.environ[k] for k in FORWARDED_ENV if os.environ.get(k)}
    params = StdioServerParameters(command=settings.mes_mcp_command, args=settings.mes_mcp_args, env=env)
    return await connect_mcp_tools(stack, params)


# ---------------------------------------------------------------- 가짜 MES(가상 값, MES 응답 형식과 같음)

_DAY = {"type": "string", "description": "생산일 yyyy-MM-dd"}
_FROM = {"type": "string", "description": "시작 시각 ISO 8601. 생산일은 KST 08:00 시작"}
_TO = {"type": "string", "description": "끝 시각 ISO 8601(포함하지 않음)"}
_CAUTION = (
    "원인 후보는 상관이지 원인이 아닙니다. "  # MES McpAnswer.CorrelationCaution 과 같은 문구
    "홀드·레시피 변경 같은 조치는 현장 확인 뒤 사람이 기존 승인 흐름으로 결정합니다."
)


def _s(kind: str, text: str, **evidence: str) -> dict[str, Any]:
    return {"kind": kind, "text": text, "evidence": [{"key": k, "value": v} for k, v in evidence.items()]}


def _answer(tool: str, path: str, sentences: list[dict[str, Any]], caution: str | None = None) -> str:
    body: dict[str, Any] = {"tool": tool, "source": f"가상 MES GET {path}", "sentences": sentences}
    if caution:
        body["caution"] = caution
    return json.dumps(body, ensure_ascii=False)


def _equipment_status(args: dict[str, Any]) -> str:
    return _answer(
        "equipment_status",
        "/api/v1/dashboard",
        [
            _s(
                "equipment",
                "설비 CHG-03 현황판 상태 Alarm, 활성 알람 1건, 통신 지연 없음.",
                설비="CHG-03",
                상태="Alarm",
                활성알람="1",
                통신지연="없음",
            )
        ],
    )


def _trace_cell(args: dict[str, Any]) -> str:
    cell = args["cellId"]
    return _answer(
        "trace_cell",
        f"/api/v1/cells/{cell}/trace",
        [
            _s("state", f"셀 {cell}: 판정 완료, 등급 B, 홀드 아님.", 등급="B"),
            _s(
                "step",
                "화성: 설비 CHG-03, 슬롯 17, 레시피 RCP-FORM-P60 버전 3, 결과 OK.",
                설비="CHG-03",
                슬롯="17",
                레시피="RCP-FORM-P60",
                버전="3",
            ),
            _s(
                "measurement",
                "화성 측정: 용량 3.02 Ah, OCV 3.412 V, IR 18.5 mΩ.",
                용량="3.02",
                OCV="3.412",
                IR="18.5",
            ),
        ],
    )


def _defect_spike(args: dict[str, Any]) -> str:
    return _answer(
        "defect_spike",
        "/api/v1/insights/defects",
        [
            _s(
                "spike",
                "NG 율 4.8%(48/1000)로 직전 7일 1.1% 대비 급증(z 9.6).",
                **{
                    "NG 율": "4.8%",
                    "NG": "48",
                    "판정 셀": "1000",
                    "기준 기간": "7일",
                    "기준 NG 율": "1.1%",
                    "z": "9.6",
                },
            ),
            _s(
                "candidate",
                "원인 후보: 설비 CHG-03 NG 율 12.5%(30/240), 나머지 2.4%(18/760), 배수 5.2.",
                **{"설비": "CHG-03", "설비 NG 율": "12.5%", "설비 NG": "30", "설비 판정": "240"},
                **{"나머지 NG 율": "2.4%", "나머지 NG": "18", "나머지 판정": "760", "배수": "5.2"},
            ),
            _s(
                "confounded",
                "레시피 RCP-FORM-P60 은 이 기간 CHG-03 에서만 쓰여 설비와 구분할 수 없음(교락).",
                레시피="RCP-FORM-P60",
                설비="CHG-03",
            ),
        ],
        _CAUTION,
    )


def _downtime_pareto(args: dict[str, Any]) -> str:
    return _answer(
        "downtime_pareto",
        "/api/v1/insights/downtime",
        [
            _s(
                "pareto",
                "비가동 1위 사유: 접촉 불량 — 세정, 7건 95분.",
                사유="접촉 불량 — 세정",
                건수="7",
                시간="95분",
            ),
            _s(
                "repeat",
                "반복 정지: CHG-03 CHG_CONTACT_NG 24시간 안에 4회.",
                설비="CHG-03",
                알람="CHG_CONTACT_NG",
                기준="24시간",
                횟수="4",
            ),
            _s("mttr", "CHG-03 MTTR 13.6분, MTBF 5.1시간.", MTTR="13.6분", MTBF="5.1시간"),
            _s("missing", "기한 넘긴 사유 미입력 2건.", 미입력="2"),
        ],
    )


def _oee(args: dict[str, Any]) -> str:
    return _answer(
        "oee",
        "/api/v1/performance/oee",
        [
            _s(
                "oee",
                "CHG-01 OEE 82.4%(가용률 93.0% × 성능 95.1% × 품질 93.2%).",
                OEE="82.4%",
                가용률="93.0%",
                성능="95.1%",
                품질="93.2%",
            ),
            _s(
                "oee",
                "CHG-03 OEE 64.3%(가용률 81.0% × 성능 94.0% × 품질 84.5%).",
                OEE="64.3%",
                가용률="81.0%",
                성능="94.0%",
                품질="84.5%",
            ),
        ],
    )


def _spc_alarms(args: dict[str, Any]) -> str:
    return _answer(
        "spc_alarms",
        "/api/v1/quality/spc/recommendations",
        [
            _s(
                "recommendation",
                "열린 홀드 권고 1건: CHG-03 용량 관리도 규칙 1(3σ 이탈), 대상 셀 312개, 품질 담당 승인 대기.",
                **{"열린 권고": "1", "규칙": "1", "이탈": "3σ", "대상 셀": "312"},
            ),
        ],
    )


def _daily_report(args: dict[str, Any]) -> str:
    return _answer(
        "daily_report",
        f"/api/v1/insights/daily?day={args['day']}",
        [
            _s("production", "판정 1000셀, NG 48셀(4.8%).", 판정="1000", NG="48", **{"NG 율": "4.8%"}),
            _s("candidate", "불량 원인 후보: 설비 CHG-03(상관).", 설비="CHG-03"),
            _s("downtime", "비가동 합계 214분, 사유 미입력 2건.", 비가동="214분", 미입력="2"),
        ],
        _CAUTION,
    )


_FAKES: list[tuple[str, str, dict[str, Any], Any]] = [
    (
        "equipment_status",
        "설비 ID로 현황판의 상태, 활성 알람 수, 통신 지연 여부를 조회한다.",
        {"equipmentId": {"type": "string", "description": "설비 ID"}},
        _equipment_status,
    ),
    (
        "trace_cell",
        "셀 ID 로 역추적: 상태·등급·홀드, 거친 공정마다 설비·슬롯·레시피 버전·결과, "
        "화성 측정값(용량·OCV·IR).",
        {"cellId": {"type": "string", "description": "셀 ID"}},
        _trace_cell,
    ),
    (
        "defect_spike",
        "기간 [from, to) 의 NG 율을 직전 7일과 비교해 급증인지(z ≥ 3) 판정하고, "
        "급증이면 설비·레시피·시간대별 원인 후보(상관)를 돌려준다. 기간을 빼면 최근 24시간.",
        {"from": _FROM, "to": _TO},
        _defect_spike,
    ),
    (
        "downtime_pareto",
        "기간 [from, to) 비가동 패턴: 사유·설비 파레토, 24시간 3회 이상 반복 정지, "
        "설비별 MTTR/MTBF, 사유 미입력.",
        {"from": _FROM, "to": _TO},
        _downtime_pareto,
    ),
    (
        "oee",
        "설비별 OEE = 가용률 × 성능 × 품질. from·to 를 빼면 현재 교대.",
        {"from": _FROM, "to": _TO},
        _oee,
    ),
    (
        "spc_alarms",
        "SPC 이상 신호로 생긴 홀드 권고 목록. 권고를 승인·기각하지는 않는다.",
        {"openOnly": {"type": "boolean", "default": True}},
        _spc_alarms,
    ),
    (
        "daily_report",
        "생산일(KST 08:00 시작) 일일 리포트: 생산·품질·불량 원인 후보·비가동·미입력 문장과 근거.",
        {"day": _DAY},
        _daily_report,
    ),
]


class FakeMesTool:
    read_only = True

    def __init__(self, name: str, description: str, properties: dict[str, Any], handler: Any) -> None:
        required = [k for k in properties if k in {"cellId", "day", "equipmentId"}]
        self.remote_name = name
        self.handler = handler
        self.spec = ToolSpec(
            name=f"{PREFIX}{name}",
            description=f"{description} (가상 MES 데이터)",
            parameters={"type": "object", "properties": properties, "required": required},
        )

    async def run(self, args: dict[str, Any], ctx: ToolContext) -> ToolResult:
        if self.remote_name == "equipment_status" and args.get("equipmentId") != "CHG-03":
            return ToolResult.failure("가상 현황판에 없는 설비입니다")
        content, evidence = parse_mes_answer(self.remote_name, self.handler(args))
        return ToolResult(ok=True, content=content, evidence=evidence)


def fake_mes_tools() -> list[FakeMesTool]:
    return [FakeMesTool(*item) for item in _FAKES]
