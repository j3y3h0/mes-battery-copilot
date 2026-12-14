from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from scripts.local_demo import create_demo


def test_local_demo_restart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COPILOT_ENV", "test")
    monkeypatch.setenv("COPILOT_DATABASE_URL", f"sqlite:///{tmp_path / 'demo.sqlite3'}")
    for _ in range(2):
        with TestClient(create_demo()) as client:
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
