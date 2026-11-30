from __future__ import annotations

from app.core.config import Settings
from app.speech.tts.base import OUTPUT_SAMPLE_RATE, PREVIEW_TEXT, VOICES, TTSProvider, Voice

__all__ = [
    "OUTPUT_SAMPLE_RATE",
    "PREVIEW_TEXT",
    "VOICES",
    "TTSProvider",
    "Voice",
    "create_tts_provider",
]


def create_tts_provider(settings: Settings) -> TTSProvider:
    if settings.tts_provider == "azure":
        from app.speech.tts.azure import AzureTTS

        key = settings.azure_speech_key.get_secret_value() if settings.azure_speech_key else None
        return AzureTTS(key, settings.azure_speech_region)
    from app.speech.tts.edge import EdgeTTS

    return EdgeTTS()
