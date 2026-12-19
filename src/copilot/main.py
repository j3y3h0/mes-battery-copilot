import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from sqlalchemy.ext.asyncio import async_sessionmaker

from copilot.agent.loop import Agent
from copilot.api.auth import dev_router, verification_key
from copilot.api.chat import router as chat_router
from copilot.api.health import router
from copilot.audit import DbAuditSink, MemoryAuditSink
from copilot.clock import SystemClock
from copilot.config import Settings, get_settings
from copilot.db.session import create_engine
from copilot.llm.demo import DemoRulesLLM
from copilot.llm.factory import build_embedding_client, build_llm_client, load_profile
from copilot.logging import configure_logging, request_id
from copilot.metrics import ChatMetrics
from copilot.rag.memory import MemoryRetriever
from copilot.rag.rerank import build_retriever
from copilot.tools.base import ToolRegistry
from copilot.tools.doc_search import SearchDocumentsTool
from copilot.tools.mes_mcp import mes_tools
from copilot.tools.orders import HttpReader, OrderTool, clients


def create_app(settings: Settings | None = None, *, demo_corpus: Path | None = None) -> FastAPI:
    config = settings or get_settings()

    if demo_corpus is not None and config.env == "prod":
        raise ValueError("운영 환경에서는 더미 모드를 사용할 수 없습니다")
    jwt_key = verification_key(config)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging(config.log_level)
        app.state.settings = config
        app.state.jwt_key = jwt_key
        app.state.clock = SystemClock()
        async with AsyncExitStack() as stack:
            if demo_corpus is not None:
                client = DemoRulesLLM()
                app.state.engine = None
                app.state.audit = MemoryAuditSink()
                retriever = await asyncio.to_thread(MemoryRetriever, demo_corpus)
            else:
                profile = load_profile(config.providers_file, config.llm_profile)
                client = build_llm_client(profile)
                app.state.embedder = embedder = build_embedding_client(profile)
                stack.push_async_callback(embedder.close)
                app.state.engine = engine = create_engine(config)
                stack.push_async_callback(engine.dispose)
                app.state.sessions = sessions = async_sessionmaker(engine, expire_on_commit=False)
                retriever = build_retriever(sessions, embedder, config)
                app.state.audit = DbAuditSink(sessions)
            app.state.llm = client
            stack.push_async_callback(client.close)
            app.state.retriever = retriever
            registry = ToolRegistry()
            if config.erp_url and config.mes_url and config.mes_read_token.get_secret_value():
                erp, mes = clients(config)
                await stack.enter_async_context(erp)
                await stack.enter_async_context(mes)
                registry.register(OrderTool(HttpReader(erp), HttpReader(mes)))
            registry.register(SearchDocumentsTool(retriever))
            for tool in await mes_tools(config, stack):
                registry.register(tool)
            app.state.tools = registry
            app.state.agent = Agent(client, registry, app.state.clock, config.max_agent_steps)
            yield

    app = FastAPI(lifespan=lifespan)
    app.state.metrics = None
    if config.metrics_enabled:
        metrics = ChatMetrics()
        app.state.metrics = metrics
        app.add_api_route("/metrics", metrics.scrape, methods=["GET"], include_in_schema=False)
    app.include_router(router)
    app.include_router(chat_router)
    if config.env != "prod" and not config.external_auth:
        app.include_router(dev_router)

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
