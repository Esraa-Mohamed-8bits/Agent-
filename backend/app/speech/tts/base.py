"""Text-to-speech provider interface and the voice catalog.

Every provider streams raw PCM16 little-endian mono at `OUTPUT_SAMPLE_RATE`.
The browser can then schedule chunks gaplessly with WebAudio, with no codec
on the client and no extra decoding latency.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from typing import Protocol

OUTPUT_SAMPLE_RATE = 24_000


@dataclass(frozen=True)
class Voice:
    id: str  # stable id used by the API/UI: "female" | "male"
    gender: str
    label_ar: str
    label_en: str
    provider_voice: str  # provider-specific voice name
    locale: str = "ar-EG"
    # Same-gender backup voice used by the hedged request when the primary voice
    # is in a slow period on the service (measured: 6-16 s first-audio episodes).
    fallback_provider_voice: str | None = None
    fallback_locale: str = "ar-SA"

    def fallback(self) -> Voice | None:
        if not self.fallback_provider_voice:
            return None
        return replace(
            self,
            provider_voice=self.fallback_provider_voice,
            locale=self.fallback_locale,
            fallback_provider_voice=None,
        )


# Native Egyptian Arabic neural voices (Microsoft), served by both the Azure
# Speech API and edge-tts. Voice selection is independent of the agent logic.
VOICES: dict[str, Voice] = {
    "female": Voice(
        "female",
        "female",
        "سلمى (صوت نسائي مصري)",
        "Salma (Egyptian female)",
        "ar-EG-SalmaNeural",
        fallback_provider_voice="ar-SA-ZariyahNeural",
    ),
    "male": Voice(
        "male",
        "male",
        "شاكر (صوت رجالي مصري)",
        "Shakir (Egyptian male)",
        "ar-EG-ShakirNeural",
        fallback_provider_voice="ar-SA-HamedNeural",
    ),
}

PREVIEW_TEXT = "أهلًا بيك في نيوروفا للإلكترونيات! أنا نيورا، أقدر أساعدك إزاي النهارده؟"


class TTSProvider(Protocol):
    name: str

    def stream(self, text: str, voice: Voice) -> AsyncIterator[bytes]:
        """Yield PCM16 mono chunks at OUTPUT_SAMPLE_RATE as soon as they are available."""
        ...

    async def aclose(self) -> None: ...
