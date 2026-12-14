import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from sqlalchemy.ext.asyncio import async_sessionmaker

from copilot.api.health import router
from copilot.clock import SystemClock
from copilot.config import Settings, get_settings
from copilot.db.session import create_engine
from copilot.llm.factory import build_llm_client, load_profile
from copilot.logging import configure_logging, request_id


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging(config.log_level)
        app.state.settings = config
        app.state.clock = SystemClock()
        profile = load_profile(config.providers_file, config.llm_profile)
        app.state.llm = client = build_llm_client(profile)
        app.state.engine = engine = create_engine(config)
        app.state.sessions = async_sessionmaker(engine, expire_on_commit=False)
        try:
            yield
        finally:
            await engine.dispose()
            await client.close()

    app = FastAPI(lifespan=lifespan)
    app.include_router(router)

    @app.middleware("http")
    async def trace(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        token = request_id.set(request.headers.get("X-Request-ID") or uuid4().hex)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id.get()
            logging.getLogger(__name__).info("HTTP %s %s", request.method, response.status_code)
            return response
        finally:
            request_id.reset(token)

    return app
