"""FastAPI application factory for Neurova AI."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.routes import health
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, log_event
from app.utils.latency import LatencyStats

logger = logging.getLogger("neurova")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    app.state.latency_stats = LatencyStats()
    log_event(
        logger,
        "startup",
        environment=settings.environment,
        llm_model=settings.llm_model,
        stt_provider=settings.stt_provider,
        tts_provider=settings.tts_provider,
        services=settings.configured_services(),
    )
    yield
    log_event(logger, "shutdown")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)

    app = FastAPI(
        title="Neurova AI — Arabic Voice Agent API",
        version=__version__,
        description=(
            "Real-time Arabic (Egyptian + MSA) customer-service voice agent. "
            "REST endpoints for each pipeline stage plus a WebSocket for streaming voice turns."
        ),
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type", "X-API-Key"],
    )
    register_exception_handlers(app)
    app.include_router(health.router)
    return app


app = create_app()
