"""Windows 로컬 준비 상태를 확인하는 읽기 전용 더미 API."""

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Literal

from fastapi import FastAPI
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class DemoSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="COPILOT_", env_file=".env", extra="ignore")

    env: Literal["dev", "test"] = "dev"
    database_url: str = Field(default="sqlite:///./.local/demo.sqlite3", pattern=r"^sqlite:///.+")


def create_demo() -> FastAPI:
    settings = DemoSettings()
    path = Path(settings.database_url.removeprefix("sqlite:///"))
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS demo_equipment (code TEXT PRIMARY KEY, status TEXT NOT NULL)")
        db.executemany(
            "INSERT INTO demo_equipment VALUES (?, ?) ON CONFLICT(code) DO NOTHING",
            [("FM-101", "가동"), ("FM-102", "점검")],
        )

    app = FastAPI(title="가상 설비 조회 데모")

    @app.get("/demo/equipment")
    def equipment() -> list[dict[str, str]]:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            rows = db.execute("SELECT code, status FROM demo_equipment ORDER BY code")
            return [{"code": code, "status": status} for code, status in rows]

    return app
