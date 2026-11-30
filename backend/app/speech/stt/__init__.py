from __future__ import annotations

from app.core.config import Settings
from app.core.errors import ServiceNotConfiguredError
from app.speech.stt.base import STTProvider, Transcription
from app.speech.stt.groq_whisper import GroqWhisperSTT
from app.speech.stt.local_whisper import LocalWhisperSTT

__all__ = ["STTProvider", "Transcription", "create_stt_provider"]


def create_stt_provider(settings: Settings) -> STTProvider:
    if settings.stt_provider == "groq":
        key = settings.groq_api_key.get_secret_value() if settings.groq_api_key else None
        return GroqWhisperSTT(key, settings.groq_stt_model)
    if settings.stt_provider == "local":
        return LocalWhisperSTT(settings.local_whisper_model)
    raise ServiceNotConfiguredError(
        f"STT provider '{settings.stt_provider}' is not implemented yet (planned with Azure, Phase 4)"
    )
