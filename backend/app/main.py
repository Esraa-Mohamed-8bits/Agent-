"""FastAPI application factory for Neurova AI."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.agents.graph import ActionExecutor as ActionExecutorProtocol
from app.agents.groq_llm import GroqLLM
from app.agents.llm import LLM, ClaudeLLM
from app.api.routes import conversations, health, integrations, stt, voices, ws
from app.core.config import get_settings
from app.core.errors import ServiceNotConfiguredError, register_exception_handlers
from app.core.logging import configure_logging, log_event
from app.core.security import SlidingWindowLimiter
from app.integrations.factory import build_integrations
from app.memory.store import ConversationStore
from app.services.conversation_service import ConversationService
from app.speech.stt import STTProvider, create_stt_provider
from app.speech.tts import TTSProvider, create_tts_provider
from app.utils.latency import LatencyStats

logger = logging.getLogger("neurova")


def create_app(
    *,
    llm: LLM | None = None,
    stt_provider: STTProvider | None = None,
    actions: ActionExecutorProtocol | None = None,
    database_path: str | None = None,
    tts_provider: TTSProvider | None | bool = True,
) -> FastAPI:
    """Build the app. Arguments override real providers (used by tests).

    `tts_provider=True` builds the configured provider; `None` disables speech output.
    """
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        store = ConversationStore(database_path or settings.database_path)
        await store.open()
        real_llm = llm or (
            GroqLLM(settings) if settings.llm_provider == "groq" else ClaudeLLM(settings)
        )
        real_stt = stt_provider or create_stt_provider(settings)
        app.state.latency_stats = LatencyStats()
        app.state.turn_limiter = SlidingWindowLimiter(settings.rate_limit_turns_per_minute, 60.0)
        app.state.integrations = build_integrations(settings, store)
        app.state.voice_previews = {}
        app.state.voice_preview_locks = {}
        real_tts: TTSProvider | None
        if tts_provider is True:
            try:
                real_tts = create_tts_provider(settings)
            except ServiceNotConfiguredError as exc:
                log_event(logger, "tts_unavailable", logging.WARNING, detail=exc.detail)
                real_tts = None
        else:
            real_tts = tts_provider or None
        app.state.service = ConversationService(
            settings=settings,
            store=store,
            stt=real_stt,
            llm=real_llm,
            actions=actions or app.state.integrations.actions,
            latency_stats=app.state.latency_stats,
            escalations=app.state.integrations.escalations,
            tts=real_tts,
        )
        log_event(
            logger,
            "startup",
            environment=settings.environment,
            llm_provider=settings.llm_provider,
            llm_model=settings.groq_llm_model
            if settings.llm_provider == "groq"
            else settings.llm_model,
            llm_effort=settings.llm_effort,
            stt_provider=settings.stt_provider,
            tts_provider=settings.tts_provider,
            services=settings.configured_services(),
            integrations=app.state.integrations.actions.configured,
        )
        # Warm provider connections in the background; never delays startup.
        warmups = [
            asyncio.create_task(component.warmup())
            for component in (real_llm, real_stt)
            if hasattr(component, "warmup")
        ]
        try:
            yield
        finally:
            for task in warmups:
                task.cancel()
            if hasattr(real_llm, "aclose"):
                await real_llm.aclose()
            await real_stt.aclose()
            if real_tts is not None:
                await real_tts.aclose()
            await app.state.integrations.aclose()
            await store.close()
            log_event(logger, "shutdown")

    app = FastAPI(
        title="Neurova AI — Arabic Voice Agent API",
        version=__version__,
        description=(
            "Real-time Arabic (Egyptian + MSA) customer-service voice agent for the fictional "
            "demo company Neurova Electronics. REST endpoints for each pipeline stage plus a "
            "WebSocket (`/ws/conversations/{id}`) for streaming voice turns."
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
    app.include_router(conversations.router)
    app.include_router(stt.router)
    app.include_router(integrations.router)
    app.include_router(voices.router)

    app.include_router(ws.router)
    # Serve the built web UI (frontend/dist) from the same origin, if present.
    # Mounted last so every API, health and WebSocket route takes precedence.
    frontend = Path(settings.frontend_dist)
    if frontend.is_dir() and (frontend / "index.html").is_file():
        app.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")
    return app


app = create_app()
