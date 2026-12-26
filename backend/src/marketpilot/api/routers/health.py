"""Liveness (/health) and readiness (/ready) probe endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from marketpilot.api.deps import get_app_settings
from marketpilot.core.config import Settings

router = APIRouter(tags=["infra"])


@router.get("/health")
async def health(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> dict[str, object]:
    """Liveness probe requiring no database connection."""
    manager = getattr(request.app.state, "llm_provider_manager", None)
    active_provider = (
        manager.active_provider_name if manager is not None else settings.llm_provider
    )
    return {
        "status": "ok",
        "app_name": settings.app_name,
        "demo_mode": settings.demo_mode,
        "llm_provider": active_provider,
    }


@router.get("/ready")
async def ready(request: Request) -> JSONResponse:
    """Readiness probe verifying DB connectivity without exposing DSNs or errors."""
    factory = getattr(request.app.state, "session_factory", None)
    if factory is None:
        return JSONResponse(
            status_code=503,
            content={"status": "unavailable", "database": "unconfigured"},
        )
    try:
        async with factory() as session:
            result = await session.execute(text("SELECT 1"))
            if result.scalar_one() != 1:
                raise RuntimeError("unexpected result")
    except Exception:
        return JSONResponse(
            status_code=503,
            content={"status": "unavailable", "database": "unreachable"},
        )
    checkpointer_ok = getattr(request.app.state, "checkpointer", None) is not None
    return JSONResponse(
        status_code=200,
        content={
            "status": "ready",
            "database": "ok",
            "checkpointer": "ok" if checkpointer_ok else "unconfigured",
        },
    )
