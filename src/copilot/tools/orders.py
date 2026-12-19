"""생산오더 기준으로 ERP와 MES의 원본을 따로 인용한다."""

import asyncio
import re
from typing import Any, Protocol

import httpx
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from copilot.config import Settings
from copilot.llm.types import ToolSpec
from copilot.tools.base import Evidence, ToolContext, ToolResult

ORDER = r"^[A-Za-z0-9_-]{1,32}$"


class Reader(Protocol):
    async def get(self, path: str) -> object: ...


class HttpReader:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    async def get(self, path: str) -> object:
        response = await self.client.get(path)
        if response.status_code == 404:
            return None
        return response.raise_for_status().json()


class Order(BaseModel):
    erpOrderNo: str
    itemCode: str = Field(pattern=r"^[A-Za-z0-9_.-]+$")
    quantity: int
    status: str = Field(pattern=r"^[A-Z_]+$")


class Report(BaseModel):
    erpOrderNo: str
    itemCode: str
    goodQty: int
    defectQty: int
    reportedAt: str = Field(pattern=r"^[0-9TZ:.+-]+$")


class Execution(BaseModel):
    erpOrderNo: str
    itemCode: str
    goodQty: int
    defectQty: int
    status: str = Field(pattern=r"^[A-Za-z_]+$")


class Stock(BaseModel):
    itemCode: str
    location: str = Field(pattern=r"^[A-Za-z0-9_-]+$")
    quantity: int


class OrderTool:
    read_only = True
    spec = ToolSpec(
        name="order_overview",
        description="ERP 오더번호로 계획, MES 작업지시 실행, ERP 수신 실적과 품목 전체 위치별 재고 조회",
        parameters={
            "type": "object",
            "properties": {"order": {"type": "string", "pattern": ORDER}},
            "required": ["order"],
            "additionalProperties": False,
        },
    )

    def __init__(self, erp: Reader, mes: Reader) -> None:
        self.erp = erp
        self.mes = mes

    async def run(self, args: dict[str, Any], ctx: ToolContext) -> ToolResult:
        no = args["order"]
        if not re.fullmatch(ORDER, no) or not {"supervisor", "quality", "admin"}.intersection(ctx.roles):
            return ToolResult.failure("조회 권한 또는 오더번호 확인")
        plan = f"/erp/v1/work-orders/{no}"
        production = f"/erp/v1/production-reports/{no}"
        execution = f"/api/v1/work-orders/WO-{no}"
        items: list[Evidence] = []

        def add(path: str, text: str) -> None:
            items.append(Evidence(id=f"order:{no}#{len(items)}", source=f"GET {path}", text=text))

        try:
            data = await self.erp.get(plan)
            if data is None:
                return ToolResult.failure("ERP 오더 없음")
            order = Order.model_validate(data)
            if order.erpOrderNo != no:
                return ToolResult.failure("오더 불일치")
            stock = f"/erp/v1/stock?item={order.itemCode}"
            actual, snapshot, balances = await asyncio.gather(
                self.mes.get(execution), self.erp.get(production), self.erp.get(stock)
            )
            add(plan, f"ERP {no} {order.status}, {order.itemCode} 계획 {order.quantity}개")
            for path, label, record in [
                (execution, "MES", Execution.model_validate(actual) if actual is not None else None),
                (production, "ERP 수신", Report.model_validate(snapshot) if snapshot is not None else None),
            ]:
                if record is None:
                    add(path, f"{label} 기록 없음")
                    continue
                if record.erpOrderNo != no or record.itemCode != order.itemCode:
                    return ToolResult.failure("오더 또는 품목 불일치")
                detail = record.status if isinstance(record, Execution) else record.reportedAt
                add(path, f"{label} {detail} 양품 {record.goodQty}개 불량 {record.defectQty}개")
            rows = TypeAdapter(list[Stock]).validate_python(balances)
            if any(row.itemCode != order.itemCode for row in rows):
                return ToolResult.failure("재고 품목 불일치")
            summary = ", ".join(f"{row.location} {row.quantity}개" for row in rows)
            add(stock, f"ERP {order.itemCode} 전체 재고 " + (summary or "잔량 없음"))
        except (httpx.HTTPError, ValidationError, ValueError):
            return ToolResult.failure("ERP 또는 MES 원본 조회 실패")
        return ToolResult(ok=True, content="\n".join(f"[{e.id}] {e.text}" for e in items), evidence=items)


def clients(config: Settings) -> tuple[httpx.AsyncClient, httpx.AsyncClient]:
    return (
        httpx.AsyncClient(
            base_url=config.erp_url, headers={"X-Api-Key": config.erp_api_key.get_secret_value()}
        ),
        httpx.AsyncClient(
            base_url=config.mes_url,
            headers={"Authorization": "Bearer " + config.mes_read_token.get_secret_value()},
        ),
    )
