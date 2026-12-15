import json
from collections.abc import Sequence
from contextlib import AsyncExitStack
from typing import Any

import mcp_types
import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from copilot.config import Settings
from copilot.llm.types import ToolSpec
from copilot.rag.hybrid import SearchHit
from copilot.tools.base import Evidence, ToolContext, ToolRegistry, ToolRegistryError, ToolResult
from copilot.tools.doc_search import SearchDocumentsTool, doc_evidence_id
from copilot.tools.mes_mcp import connect_mcp_tools, fake_mes_tools, mes_tools, parse_mes_answer
from copilot.tools.numbers import extract_numbers

CTX = ToolContext(user_id="op.park", roles=("operator",))


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("NG 율 4.8%(48/1000), z 9.6", ["4.8", "48", "1000", "9.6"]),
        ("합계 1,024개, 온도 -3 ℃", ["1024", "-3"]),
        ("CHG-03 RCP-FORM-P60 D4 CHG_CONTACT_NG", []),
        ("312개 중 291개", ["312", "291"]),
        ("버전 1.2.", ["1.2"]),
    ],
)
def test_extract_numbers(text: str, expected: list[str]) -> None:
    assert extract_numbers(text) == expected


def test_evidence_fills_numbers() -> None:
    assert Evidence(id="x", source="s", text="용량 3.02 Ah").numbers == ["3.02"]


class _Tool:
    def __init__(self, name: str = "echo", read_only: bool = True, fail: bool = False) -> None:
        self.read_only = read_only
        self.fail = fail
        self.spec = ToolSpec(
            name=name,
            description="d",
            parameters={"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"]},
        )

    async def run(self, args: dict[str, Any], ctx: ToolContext) -> ToolResult:
        if self.fail:
            raise RuntimeError("터짐")
        return ToolResult(ok=True, content=str(args["n"]))


async def test_registry_rules() -> None:
    registry = ToolRegistry()
    with pytest.raises(ToolRegistryError, match="조회 전용"):
        registry.register(_Tool(read_only=False))
    registry.register(_Tool())
    with pytest.raises(ToolRegistryError, match="충돌"):
        registry.register(_Tool())
    registry.register(_Tool("boom", fail=True))
    assert registry.names() == ["boom", "echo"]
    assert (await registry.run("echo", {"n": 3}, CTX)).content == "3"
    bad = await registry.run("echo", {"n": "x"}, CTX)
    assert not bad.ok and "인자 오류" in (bad.error or "")
    missing = await registry.run("nope", {}, CTX)
    assert not missing.ok and "echo" in (missing.error or "")
    boom = await registry.run("boom", {"n": 1}, CTX)
    assert not boom.ok and "터짐" in (boom.error or "")


def test_registry_rejects_bad_schema() -> None:
    tool = _Tool()
    tool.spec = ToolSpec(name="x", description="d", parameters={"type": "nonsense"})
    with pytest.raises(ToolRegistryError, match="스키마"):
        ToolRegistry().register(tool)


class _Retriever:
    def __init__(self) -> None:
        self.roles: Sequence[str] = ()

    async def search(self, query: str, roles: Sequence[str], top_k: int = 5) -> list[SearchHit]:
        self.roles = roles
        hit = SearchHit(
            "0f1e2d3c-0000-0000-0000-000000000000",
            "SOP",
            "corpus/sop.md",
            "sop",
            "3. 조치",
            "접촉 저항 20 mΩ 이하면 재가동",
            0.1,
            1,
            1,
        )
        return [hit] if "operator" in roles else []


async def test_doc_search_uses_ctx_roles() -> None:
    retriever = _Retriever()
    tool = SearchDocumentsTool(retriever)
    result = await tool.run({"query": "접촉 저항"}, CTX)
    assert retriever.roles == ("operator",)
    assert result.evidence[0].id == doc_evidence_id("0f1e2d3c-0000") == "doc:0f1e2d3c"
    assert result.evidence[0].numbers == ["3", "20"]
    assert "[doc:0f1e2d3c]" in result.content
    empty = await tool.run({"query": "x"}, ToolContext("qa", ("quality",)))
    assert empty.ok and not empty.evidence
    assert "roles" not in tool.spec.parameters["properties"]


async def test_fake_mes_tools_return_grounded_evidence() -> None:
    tools = {t.spec.name: t for t in fake_mes_tools()}
    assert set(tools) == {
        "mes_equipment_status",
        "mes_trace_cell",
        "mes_defect_spike",
        "mes_downtime_pareto",
        "mes_oee",
        "mes_spc_alarms",
        "mes_daily_report",
    }
    args = {
        "mes_equipment_status": {"equipmentId": "CHG-03"},
        "mes_trace_cell": {"cellId": "C-1"},
        "mes_daily_report": {"day": "2026-12-01"},
    }
    for name, tool in tools.items():
        result = await tool.run(args.get(name, {}), CTX)
        assert result.ok and result.evidence, name
        for item in result.evidence:
            sentence = item.text.split(" (근거:")[0]
            assert set(extract_numbers(sentence)) <= set(item.numbers), item.text


def test_parse_mes_answer_formats() -> None:
    body = {
        "tool": "oee",
        "source": "GET /api/v1/x",
        "sentences": [{"kind": "k", "text": "OEE 82.4%", "evidence": [{"key": "OEE", "value": "82.4%"}]}],
        "caution": "주의 문구",
    }
    content, evidence = parse_mes_answer("oee", json.dumps(body, ensure_ascii=False))
    assert evidence[0].id == "mes:oee#0"
    assert evidence[0].source == "GET /api/v1/x"
    assert "주의: 주의 문구" in content
    content, evidence = parse_mes_answer("oee", "형식 모름 7")
    assert evidence[0].numbers == ["7"]


async def test_mes_tools_default_is_fake() -> None:
    async with AsyncExitStack() as stack:
        tools = await mes_tools(Settings(env="test"), stack)
    assert len(tools) == 7


async def test_mcp_adapter_registers_read_only_only() -> None:
    server = MCPServer("가짜 MES")
    answer = {
        "tool": "oee",
        "source": "GET /api/v1/performance/oee",
        "sentences": [{"kind": "oee", "text": "OEE 70.0%", "evidence": [{"key": "OEE", "value": "70.0%"}]}],
    }

    @server.tool(name="oee", annotations=mcp_types.ToolAnnotations(read_only_hint=True))
    def oee(to: str | None = None) -> str:
        return json.dumps(answer, ensure_ascii=False)

    @server.tool(name="hold_cells")
    def hold_cells(cellId: str) -> str:
        return "should never be callable"

    async with AsyncExitStack() as stack:
        tools = await connect_mcp_tools(stack, server)
        assert [t.spec.name for t in tools] == ["mes_oee"]
        result = await tools[0].run({}, CTX)
        assert result.ok
        assert result.evidence[0].id == "mes:oee#0"
        assert result.evidence[0].numbers == ["70.0", "70.0"]


async def test_reconnect_checks_read_only_and_returns_fresh_evidence(monkeypatch: pytest.MonkeyPatch) -> None:
    from mcp import Client

    server = MCPServer("복구된 MES")

    @server.tool(name="oee", annotations=mcp_types.ToolAnnotations(read_only_hint=True))
    def oee() -> str:
        return json.dumps(
            {"tool": "oee", "source": "GET /api/v1/oee/current", "sentences": [{"text": "OEE 71%"}]}
        )

    async def disconnected(*args: object, **kwargs: object) -> None:
        raise ConnectionError("private endpoint")

    async with AsyncExitStack() as stack:
        tools = await connect_mcp_tools(stack, server)
        with monkeypatch.context() as patch:
            patch.setattr(Client, "call_tool", disconnected)
            failed = await tools[0].run({}, CTX)
            assert failed.error == "mes_unavailable" and not failed.evidence
            assert "private" not in failed.content
        restored = await tools[0].run({}, CTX)
        assert restored.ok and restored.evidence[0].text == "OEE 71%"


@pytest.mark.parametrize("code", [401, 403])
async def test_mes_service_token_failure_is_not_user_auth(code: int) -> None:
    server = MCPServer("인증 만료")

    @server.tool(name="oee", annotations=mcp_types.ToolAnnotations(read_only_hint=True))
    def oee() -> str:
        raise ToolError(f"MES API {code} expired")

    async with AsyncExitStack() as stack:
        tools = await connect_mcp_tools(stack, server)
        failed = await tools[0].run({}, CTX)
        assert failed.error == "mes_service_auth" and not failed.evidence


@pytest.mark.parametrize("tool", ["equipment_status", "defect_spike"])
def test_time_is_metadata_not_numeric_evidence(tool: str) -> None:
    payload = {
        "asOf": "2026-12-01T09:00:00+09:00",
        "sentences": [{"text": "알람 1건"}, {"text": "점검 필요"}],
    }
    content, items = parse_mes_answer(tool, json.dumps(payload))
    assert all(item.as_of and item.as_of.isoformat() == payload["asOf"] for item in items)
    assert "2026" not in content and items[0].numbers == ["1"]
    del payload["asOf"]
    assert parse_mes_answer(tool, json.dumps(payload))[1][0].as_of is None


@pytest.mark.parametrize("invalid", ["2026-12-01T00:00:00", "broken", 0])
def test_invalid_mes_time_rejected(invalid: object) -> None:
    with pytest.raises(ValueError):
        parse_mes_answer("equipment_status", json.dumps({"asOf": invalid, "sentences": []}))
