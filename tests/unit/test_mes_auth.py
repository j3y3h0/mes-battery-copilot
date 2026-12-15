import secrets
from datetime import UTC, datetime
from pathlib import Path

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from copilot.audit import MemoryAuditSink
from copilot.clock import FixedClock
from copilot.config import Settings
from copilot.main import create_app

NOW = datetime(2026, 12, 2, tzinfo=UTC)
CLAIM = "http://schemas.microsoft.com/ws/2008/06/identity/claims/role"


def test_rsa_trust_and_roles(tmp_path: Path) -> None:
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    path = tmp_path / "public.pem"
    path.write_bytes(
        private.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    )
    settings = Settings(
        env="test",
        database_url="sqlite:///:memory:",
        jwt_algorithms=["RS256"],
        jwt_public_key_path=path,
        jwt_issuer="mes",
        jwt_audience="copilot",
        jwt_role_claim=CLAIM,
        jwt_role_map={"Admin": "admin", "Operator": "operator"},
    )
    app = create_app(settings)
    with TestClient(app) as client:
        app.state.clock = FixedClock(NOW)
        app.state.audit = MemoryAuditSink()
        assert client.post("/v1/dev/token").status_code == 404
        now = int(NOW.timestamp())
        claims = {"sub": "user", "iss": "mes", "aud": "copilot", "exp": now + 60, "nbf": now}

        def audit(token: str) -> int:
            return client.get("/v1/audit", headers={"Authorization": f"Bearer {token}"}).status_code

        def check(**overrides: object) -> int:
            body = {**claims, CLAIM: "Admin", **overrides}
            return audit(jwt.encode(body, private, algorithm="RS256"))

        assert check() == 200
        assert check(**{CLAIM: ["unknown", "Admin"]}) == 200
        assert check(**{CLAIM: "Operator"}) == 403
        assert check(**{CLAIM: ["admin"]}) == 403
        assert check(**{CLAIM: []}) == 403
        assert audit(jwt.encode(claims, private, algorithm="RS256")) == 403
        assert check(iss="other") == 401
        assert check(aud="other") == 401
        assert check(exp=now) == 401
        assert check(nbf=now + 1) == 401
        assert check(exp="invalid") == 401
        other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        assert audit(jwt.encode({**claims, CLAIM: "Admin"}, other, algorithm="RS256")) == 401
        assert (
            audit(jwt.encode({**claims, CLAIM: "Admin"}, secrets.token_bytes(32), algorithm="HS256")) == 401
        )


def test_key_configuration() -> None:
    with pytest.raises(ValidationError):
        Settings(jwt_algorithms=["RS256"])
    with pytest.raises(ValidationError):
        Settings(jwt_algorithms=["HS256", "RS256"])
    with pytest.raises(ValidationError):
        Settings(jwt_issuer="mes", jwt_secret=SecretStr("short"))
