from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from copilot.clock import FixedClock
from copilot.config import Settings
from copilot.main import create_app


def test_health_and_request_id() -> None:
    with TestClient(create_app(Settings(env="test", database_url="sqlite:///:memory:"))) as client:
        assert client.get("/healthz").status_code == 200
        response = client.get("/readyz", headers={"X-Request-ID": "demo"})
        assert response.status_code == 200
        assert response.headers["X-Request-ID"] == "demo"


def test_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COPILOT_LOG_LEVEL", "DEBUG")
    assert Settings().log_level == "DEBUG"
    with pytest.raises(ValidationError):
        Settings(env="prod")


def test_fixed_clock() -> None:
    instant = datetime(2026, 1, 1, tzinfo=UTC)
    assert FixedClock(instant).now() == instant
