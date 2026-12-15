"""역할 인증. MES 또는 개발용 JWT(`sub`, `roles`, `exp`). 개발 환경에서만 토큰 발급 라우트를 연다."""

from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated

import jwt
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from copilot.clock import Clock
from copilot.config import Settings
from copilot.rag.chunking import ROLES, Role

ALGORITHM = "HS256"
_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Principal:
    user_id: str
    roles: tuple[str, ...]


def issue_token(settings: Settings, clock: Clock, user_id: str, roles: list[str], ttl_min: int = 60) -> str:
    now = clock.now()
    claims = {"sub": user_id, "roles": roles, "iat": now, "exp": now + timedelta(minutes=ttl_min)}
    return jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm=ALGORITHM)


def verification_key(settings: Settings) -> str | RSAPublicKey:
    """서버 시작 시 검증 방식과 키를 확정한다."""
    if settings.jwt_public_key_path is None:
        return settings.jwt_secret.get_secret_value()
    key = load_pem_public_key(settings.jwt_public_key_path.read_bytes())
    if not isinstance(key, RSAPublicKey) or key.key_size < 2048:
        raise ValueError("2048비트 이상의 RSA 공개키가 필요합니다")
    return key


def _roles(settings: Settings, value: object) -> tuple[str, ...]:
    values = [value] if isinstance(value, str) else value
    if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
        return ()
    mapped = [settings.jwt_role_map.get(v) if settings.jwt_role_map else v for v in values]
    return tuple(dict.fromkeys(r for r in mapped if r in ROLES))


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail=detail, headers={"WWW-Authenticate": "Bearer"})


async def get_principal(
    request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]
) -> Principal:
    if credentials is None:
        raise _unauthorized("token_missing")
    settings: Settings = request.app.state.settings
    clock: Clock = request.app.state.clock
    try:
        claims = jwt.decode(
            credentials.credentials,
            request.app.state.jwt_key,
            algorithms=settings.jwt_algorithms,
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={
                "require": ["sub", "exp"],
                "verify_exp": False,
                "verify_iat": False,
                "verify_nbf": False,
            },
        )
    except (jwt.InvalidTokenError, TypeError, ValueError, OverflowError) as exc:
        raise _unauthorized("token_invalid") from exc
    # 모든 시간 조건을 같은 앱 시계로 검사한다.
    now = clock.now().timestamp()
    if not isinstance(claims["sub"], str) or not claims["sub"].strip():
        raise _unauthorized("token_invalid")
    for name in ("exp", "iat", "nbf"):
        if name in claims and type(claims[name]) is not int:
            raise _unauthorized("token_invalid")
    if claims["exp"] <= now:
        raise _unauthorized("token_expired")
    if claims.get("nbf", now) > now or claims.get("iat", now) > now:
        raise _unauthorized("token_invalid")
    roles = _roles(settings, claims.get(settings.jwt_role_claim))
    if not roles:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="no_role")
    return Principal(user_id=str(claims["sub"]), roles=roles)


def require_role(role: str):
    async def check(principal: Annotated[Principal, Depends(get_principal)]) -> Principal:
        if role not in principal.roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail=f"role_required:{role}")
        return principal

    return check


class DevTokenRequest(BaseModel):
    user_id: str = Field(min_length=1, max_length=64)
    roles: list[Role] = Field(min_length=1)


dev_router = APIRouter(prefix="/v1/dev", tags=["dev"])


@dev_router.post("/token")
async def dev_token(body: DevTokenRequest, request: Request) -> dict[str, str]:
    """개발·테스트 전용. 운영(env=prod)에서는 이 라우터 자체를 붙이지 않는다."""
    token = issue_token(request.app.state.settings, request.app.state.clock, body.user_id, list(body.roles))
    return {"access_token": token, "token_type": "bearer"}
