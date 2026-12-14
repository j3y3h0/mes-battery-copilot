from fastapi import APIRouter, Request, Response

from copilot import __version__

router = APIRouter()


@router.get("/healthz")
async def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@router.get("/readyz")
async def ready(request: Request, response: Response) -> dict[str, object]:
    ok = await request.app.state.llm.health()
    if not ok:
        response.status_code = 503
    return {"status": "ok" if ok else "unavailable", "checks": {"llm": ok}}
