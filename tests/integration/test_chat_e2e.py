from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from copilot.config import Settings
from copilot.db.session import create_engine, run_db
from copilot.llm.embedding import FakeEmbeddingClient
from copilot.main import create_app
from copilot.rag.ingest import ingest_corpus


def _ingest(settings: Settings) -> None:
    async def go() -> None:
        engine = create_engine(settings)
        try:
            async with AsyncSession(engine, expire_on_commit=False) as session:
                await ingest_corpus(Path("corpus"), session, FakeEmbeddingClient(settings.embed_dim))
        finally:
            await engine.dispose()

    run_db(go())


@pytest.mark.integration
def test_chat_end_to_end_with_db_audit(database_url: str) -> None:
    settings = Settings(env="test", database_url=database_url, llm_profile="fake")
    _ingest(settings)
    with TestClient(create_app(settings)) as client:
        assert client.get("/readyz").json()["checks"] == {"llm": True, "db": True}

        def headers(user: str, role: str) -> dict[str, str]:
            token = client.post("/v1/dev/token", json={"user_id": user, "roles": [role]}).json()
            return {"Authorization": f"Bearer {token['access_token']}"}

        body = client.post(
            "/v1/chat",
            json={"question": "CHG_CONTACT_NG 알람 뜨면 접촉 저항 기준이 뭐야?"},
            headers=headers("op.park", "operator"),
        ).json()
        assert body["guard"]["passed"]
        assert any("sop_contact_ng.md" in e["source"] for e in body["evidence"])
        assert all("report_8d" not in e["source"] for e in body["evidence"])

        audit = client.get("/v1/audit?limit=5", headers=headers("admin.it", "admin")).json()
        assert any(r["user_id"] == "op.park" and r["question"].startswith("CHG_CONTACT_NG") for r in audit)
