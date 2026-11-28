import asyncio
import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Request, Response

from app.schemas.health import DependencyHealth, HealthResponse, LiveResponse

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/health", tags=["health"])


async def _dependency(name: str, check: object) -> DependencyHealth:
    try:
        latency_ms = await check()  # type: ignore[operator]
        return DependencyHealth(status="up", latency_ms=round(float(latency_ms), 2))
    except Exception:
        logger.warning("dependency readiness check failed", extra={"dependency": name})
        return DependencyHealth(status="down", latency_ms=None)


@router.get("/live", response_model=LiveResponse)
async def live(request: Request) -> LiveResponse:
    settings = request.app.state.settings
    return LiveResponse(
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        timestamp=datetime.now(UTC),
    )


@router.get("/ready", response_model=HealthResponse)
async def ready(request: Request, response: Response) -> HealthResponse:
    settings = request.app.state.settings
    database_check, cache_check = await asyncio.gather(
        _dependency("database", request.app.state.database.check),
        _dependency("cache", request.app.state.cache.check),
    )
    overall = "healthy" if database_check.status == cache_check.status == "up" else "degraded"
    if overall != "healthy":
        response.status_code = 503

    return HealthResponse(
        status=overall,
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        timestamp=datetime.now(UTC),
        dependencies={
            "database": database_check,
            "cache": cache_check,
        },
    )
