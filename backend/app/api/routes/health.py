from __future__ import annotations

from fastapi import APIRouter, Request

from app import __version__
from app.core.config import get_settings
from app.schemas.common import HealthResponse, LatencySummary, ReadinessResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Liveness probe")
async def health() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        app=settings.app_name, version=__version__, environment=settings.environment
    )


@router.get("/health/ready", response_model=ReadinessResponse, summary="Readiness probe")
async def readiness() -> ReadinessResponse:
    """Report which external services are configured (never their credentials).

    `degraded` means the API is up but a voice turn cannot complete end to end.
    """
    services = get_settings().configured_services()
    core = ("llm", "stt", "tts")
    status = "ready" if all(services[name] for name in core) else "degraded"
    return ReadinessResponse(status=status, services=services)


@router.get("/metrics", response_model=LatencySummary, summary="Rolling latency summary (ms)")
async def metrics(request: Request) -> LatencySummary:
    return LatencySummary(stages=request.app.state.latency_stats.summary())
