from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from scripts.local_demo import create_demo


def test_local_demo_restart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COPILOT_ENV", "test")
    monkeypatch.setenv("COPILOT_DATABASE_URL", f"sqlite:///{tmp_path / 'demo.sqlite3'}")
    monkeypatch.setattr("copilot.main.create_engine", lambda *_: pytest.fail("DB 엔진 생성 시도"))
    for _ in range(2):
        with TestClient(create_demo()) as client:
            assert client.get("/readyz").json()["mode"] == "memory"
            assert "질문 보내기" in client.get("/").text
            response = client.get("/demo/equipment")
            assert response.status_code == 200
            assert response.json() == [
                {"code": "FM-101", "status": "가동"},
                {"code": "FM-102", "status": "점검"},
            ]


def test_demo_rejects_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COPILOT_ENV", "prod")
    with pytest.raises(ValidationError):
        create_demo()


def test_memory_chat_acl_and_audit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COPILOT_DATABASE_URL", "bad://unreachable")
    with TestClient(create_demo()) as client:

        def headers(role: str) -> dict[str, str]:
            data = client.post("/v1/dev/token", json={"user_id": "demo", "roles": [role]}).json()
            return {"Authorization": "Bearer " + data["access_token"]}

        for role in ("operator", "quality"):
            result = client.post(
                "/v1/chat", headers=headers(role), json={"question": "CHG-03 용량 미달 8D 근본 원인"}
            ).json()
            assert any("report_8d" in e["source"] for e in result["evidence"]) == (role == "quality")
        stream = client.post(
            "/v1/chat", headers=headers("supervisor"), json={"question": "OEE 알려줘", "stream": True}
        )
        assert "event: done" in stream.text and "mes_oee" in stream.text
        assert len(client.get("/v1/audit", headers=headers("admin")).json()) == 3
