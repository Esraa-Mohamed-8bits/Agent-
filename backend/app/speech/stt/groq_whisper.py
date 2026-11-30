"""Groq-hosted Whisper speech-to-text (HTTPS, one pooled connection)."""

from __future__ import annotations

import logging
import time

import httpx

from app.core.errors import ExternalServiceError, ServiceNotConfiguredError
from app.core.logging import log_event
from app.speech.stt.base import DOMAIN_PROMPT, Transcription
from app.utils.http import KEEPALIVE

logger = logging.getLogger(__name__)

GROQ_BASE_URL = "https://api.groq.com/openai/v1"


class GroqWhisperSTT:
    name = "groq"

    def __init__(
        self,
        api_key: str | None,
        model: str = "whisper-large-v3-turbo",
        *,
        base_url: str = GROQ_BASE_URL,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout_s: float = 15.0,
    ) -> None:
        self.model = model
        self._api_key = api_key
        self._client = httpx.AsyncClient(
            limits=KEEPALIVE,
            base_url=base_url,
            timeout=httpx.Timeout(timeout_s, connect=5.0),
            transport=transport,
            headers={"Authorization": f"Bearer {api_key}"} if api_key else {},
        )

    async def transcribe(self, wav_bytes: bytes, audio_seconds: float) -> Transcription:
        if not self._api_key:
            raise ServiceNotConfiguredError("GROQ_API_KEY is not set")
        started = time.perf_counter()
        try:
            response = await self._client.post(
                "/audio/transcriptions",
                files={"file": ("utterance.wav", wav_bytes, "audio/wav")},
                data={
                    "model": self.model,
                    "language": "ar",
                    "temperature": "0",
                    "response_format": "json",
                    "prompt": DOMAIN_PROMPT,
                },
            )
        except httpx.HTTPError as exc:
            raise ExternalServiceError(f"STT request failed: {type(exc).__name__}") from exc
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        if response.status_code in (401, 403):
            raise ServiceNotConfiguredError("Groq API key rejected")
        if response.status_code >= 400:
            raise ExternalServiceError(f"STT error {response.status_code}")
        text = response.json().get("text", "").strip()
        log_event(
            logger,
            "stt_done",
            provider=self.name,
            model=self.model,
            audio_s=round(audio_seconds, 2),
            latency_ms=latency_ms,
            chars=len(text),
        )
        return Transcription(
            text=text,
            provider=self.name,
            model=self.model,
            audio_seconds=audio_seconds,
            latency_ms=latency_ms,
            language="ar",
        )

    async def warmup(self) -> None:
        """Open the TLS connection before the first user turn (best effort)."""
        if self._api_key:
            try:
                await self._client.get("/models")
            except httpx.HTTPError:
                pass

    async def aclose(self) -> None:
        await self._client.aclose()
