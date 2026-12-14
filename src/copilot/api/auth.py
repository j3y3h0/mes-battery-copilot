"""역할 인증. HS256 JWT(`sub`, `roles`, `exp`). 개발 환경에서만 토큰 발급 라우트를 연다."""

from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated

import jwt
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
        # 만료는 앱 시계(Clock)로 검사한다(테스트 결정성, AGENTS.md §3).
        claims = jwt.decode(
            credentials.credentials,
            settings.jwt_secret.get_secret_value(),
            algorithms=[ALGORITHM],
            options={"require": ["sub", "exp"], "verify_exp": False, "verify_iat": False},
        )
    except jwt.InvalidTokenError as exc:
        raise _unauthorized("token_invalid") from exc
    if float(claims["exp"]) <= clock.now().timestamp():
        raise _unauthorized("token_expired")
    roles = tuple(r for r in claims.get("roles", []) if r in ROLES)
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
