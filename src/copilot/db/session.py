import asyncio
import sys
from collections.abc import AsyncIterator, Coroutine
from typing import Any

from fastapi import Request
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from copilot.config import Settings


def run_db[T](task: Coroutine[Any, Any, T]) -> T:
    if sys.platform == "win32":
        return asyncio.run(task, loop_factory=asyncio.SelectorEventLoop)
    return asyncio.run(task)


def create_engine(settings: Settings) -> AsyncEngine:
    url = make_url(settings.database_url)
    if url.drivername == "sqlite":
        url = url.set(drivername="sqlite+aiosqlite")
    return create_async_engine(url, pool_pre_ping=True)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.sessions() as session:
        yield session


async def db_ready(engine: AsyncEngine) -> bool:
    try:
        async with asyncio.timeout(3), engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        return True
    except (OSError, TimeoutError, SQLAlchemyError):
        return False
