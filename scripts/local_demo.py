"""DB 연결 없이 실제 채팅 API와 로컬 문서 검색을 실행한다."""

import os
from pathlib import Path
from secrets import token_urlsafe
from typing import Self

from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import SecretStr, model_validator
from pydantic_settings import SettingsConfigDict

from copilot.config import Settings
from copilot.main import create_app


class DemoSettings(Settings):
    model_config = SettingsConfigDict(env_file=None)

    @model_validator(mode="after")
    def local_only(self) -> Self:
        if self.env == "prod":
            raise ValueError("운영 환경에서는 더미를 실행할 수 없습니다")
        return self


def create_demo() -> FastAPI:
    settings = DemoSettings(
        llm_profile="fake",
        jwt_secret=SecretStr(os.environ.get("COPILOT_JWT_SECRET") or token_urlsafe(48)),
        mes_mcp_enabled=os.environ.get("COPILOT_MES_MCP_ENABLED", "false").lower() == "true",
    )
    app = create_app(settings, demo_corpus=Path(__file__).resolve().parents[1] / "corpus")

    if not settings.external_auth:

        @app.get("/", include_in_schema=False)
        def home() -> FileResponse:
            return FileResponse(Path(__file__).with_name("local_demo.html"))

    @app.get("/demo/equipment")
    def equipment() -> list[dict[str, str]]:
        return [{"code": "FM-101", "status": "가동"}, {"code": "FM-102", "status": "점검"}]

    return app
