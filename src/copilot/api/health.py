from fastapi import APIRouter

from copilot import __version__

router = APIRouter()


@router.get("/healthz")
async def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@router.get("/readyz")
async def ready() -> dict[str, object]:
    return {"status": "ok", "checks": {}}
