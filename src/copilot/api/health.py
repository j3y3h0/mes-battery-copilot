from fastapi import APIRouter, Request, Response

from copilot import __version__
from copilot.db.session import db_ready

router = APIRouter()


@router.get("/healthz")
async def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@router.get("/readyz")
async def ready(request: Request, response: Response) -> dict[str, object]:
    ok = await request.app.state.llm.health()
    if request.app.state.engine is None:
        if not ok:
            response.status_code = 503
        return {"status": "ok" if ok else "unavailable", "mode": "memory", "checks": {"llm": ok}}
    checks = {"llm": ok, "db": await db_ready(request.app.state.engine)}
    ok = all(checks.values())
    if not ok:
        response.status_code = 503
    return {"status": "ok" if ok else "unavailable", "checks": checks}
