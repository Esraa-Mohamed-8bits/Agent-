"""Offline fallback: faster-whisper on CPU (optional dependency).

Install with `pip install -r backend/requirements-local-stt.txt`. The model is
loaded once and inference runs in a worker thread so it never blocks the event
loop. On this project's 4-vCPU, no-GPU dev machine only small models are
realistic within the latency budget (to be measured in Phase 6).
"""

from __future__ import annotations

import asyncio
import io
import time
from typing import Any

from app.core.errors import ServiceNotConfiguredError
from app.speech.stt.base import DOMAIN_PROMPT, Transcription


class LocalWhisperSTT:
    name = "local"

    def __init__(self, model_size: str = "small") -> None:
        self.model = model_size
        self._model: Any = None
        self._lock = asyncio.Lock()

    def _load(self) -> Any:
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise ServiceNotConfiguredError(
                "faster-whisper is not installed (requirements-local-stt.txt)"
            ) from exc
        return WhisperModel(self.model, device="cpu", compute_type="int8")

    def _run(self, wav_bytes: bytes) -> str:
        segments, _ = self._model.transcribe(
            io.BytesIO(wav_bytes),
            language="ar",
            beam_size=1,
            vad_filter=False,
            initial_prompt=DOMAIN_PROMPT,
        )
        return " ".join(segment.text.strip() for segment in segments).strip()

    async def transcribe(self, wav_bytes: bytes, audio_seconds: float) -> Transcription:
        async with self._lock:
            if self._model is None:
                self._model = await asyncio.to_thread(self._load)
            started = time.perf_counter()
            text = await asyncio.to_thread(self._run, wav_bytes)
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        return Transcription(
            text=text,
            provider=self.name,
            model=self.model,
            audio_seconds=audio_seconds,
            latency_ms=latency_ms,
            language="ar",
        )

    async def aclose(self) -> None:
        self._model = None
