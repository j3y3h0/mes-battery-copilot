"""감사 로그. 누가 무엇을 물었고, 어떤 도구·근거로 무엇을 답했는지 남긴다. 저장 실패가 응답을 막지 않는다."""

import logging
from collections import deque
from datetime import datetime
from typing import Any, Protocol

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from copilot.db.models import AuditLog

logger = logging.getLogger(__name__)


class AuditRecord(BaseModel):
    at: datetime
    user_id: str
    roles: list[str]
    question: str
    answer: str
    tool_calls: list[dict[str, Any]]
    evidence_ids: list[str]
    guard_result: dict[str, Any]
    llm_profile: str
    llm_model: str
    latency_ms: float


class AuditSink(Protocol):
    async def write(self, record: AuditRecord) -> None: ...
    async def recent(self, limit: int) -> list[AuditRecord]: ...


class MemoryAuditSink:
    def __init__(self, size: int = 1000) -> None:
        self.records: deque[AuditRecord] = deque(maxlen=size)

    async def write(self, record: AuditRecord) -> None:
        self.records.append(record)

    async def recent(self, limit: int) -> list[AuditRecord]:
        return list(reversed(self.records))[:limit]


class DbAuditSink:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self.sessions = sessions

    async def write(self, record: AuditRecord) -> None:
        async with self.sessions() as session:
            session.add(AuditLog(**record.model_dump()))
            await session.commit()

    async def recent(self, limit: int) -> list[AuditRecord]:
        async with self.sessions() as session:
            rows = await session.scalars(select(AuditLog).order_by(AuditLog.at.desc()).limit(limit))
            return [AuditRecord.model_validate(row, from_attributes=True) for row in rows]


async def safe_write(sink: AuditSink, record: AuditRecord) -> bool:
    try:
        await sink.write(record)
    except Exception as exc:  # 감사 저장 실패는 경고만 남기고 응답은 그대로 보낸다
        logger.warning("감사 로그 저장 실패: %s", exc)
        return False
    return True
