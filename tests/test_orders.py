from copilot.tools.base import ToolContext, ToolRegistry
from copilot.tools.orders import OrderTool


class Source:
    def __init__(self, wrong: bool = False) -> None:
        self.wrong = wrong
        self.calls: list[str] = []

    async def get(self, path: str) -> object:
        self.calls.append(path)
        shared = {"erpOrderNo": "O1", "itemCode": "CELL-P55"}
        if path.startswith("/api/"):
            return {**shared, "goodQty": 8, "defectQty": 1, "status": "Running"}
        if path.startswith("/erp/v1/stock"):
            return [{"itemCode": "other" if self.wrong else "CELL-P55", "quantity": 7, "location": "FG-A"}]
        if "production-reports" in path:
            return None
        return {**shared, "quantity": 10, "status": "RELEASED"}


async def test_cross_system_evidence() -> None:
    source = Source()
    registry = ToolRegistry()
    registry.register(OrderTool(source, source))
    ctx = ToolContext("leader", ("supervisor",))
    result = await registry.run("order_overview", {"order": "O1"}, ctx)
    assert result.ok and len(result.evidence) == 4
    assert "양품 8개" in result.content and "수신 기록 없음" in result.content
    assert "FG-A 7개" in result.content
    assert {e.source for e in result.evidence} == {"GET " + p for p in source.calls}
    assert not (await OrderTool(Source(True), source).run({"order": "O1"}, ctx)).ok


async def test_denied_before_http() -> None:
    source = Source()
    tool = OrderTool(source, source)
    assert not (await tool.run({"order": "../auth"}, ToolContext("a", ("admin",)))).ok
    assert not (await tool.run({"order": "O1"}, ToolContext("a", ("operator",)))).ok
    assert not source.calls


async def test_demo_chat() -> None:
    from datetime import UTC, datetime

    from copilot.agent.loop import Agent
    from copilot.clock import FixedClock
    from copilot.llm.demo import DemoRulesLLM

    registry = ToolRegistry()
    registry.register(OrderTool(Source(), Source()))
    agent = Agent(DemoRulesLLM(), registry, FixedClock(datetime(2027, 1, 1, tzinfo=UTC)))
    result = await agent.run("생산오더 O1 실적과 재고", ToolContext("a", ("supervisor",)))
    assert "FG-A 7개" in result.answer and "[근거: order:O1#3]" in result.answer
