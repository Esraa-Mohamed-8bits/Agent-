from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass
class Transcription:
    text: str
    provider: str
    model: str
    audio_seconds: float
    latency_ms: float
    language: str | None = None


class STTProvider(Protocol):
    name: str

    async def transcribe(self, wav_bytes: bytes, audio_seconds: float) -> Transcription: ...

    async def aclose(self) -> None: ...


# Short domain prompt: biases Whisper toward the company's vocabulary and
# Egyptian spelling of common words (Whisper uses it as preceding context).
DOMAIN_PROMPT = (
    "مكالمة خدمة عملاء مع نيوروفا للإلكترونيات. الأوردر رقم NV-10234، الشحن، الاسترجاع، "
    "الضمان، التقسيط، إنستاباي، لابتوب NovaBook، سماعة Nova Buds، موبايل Nova X5. "
    "عايز أعرف الطلب بتاعي وصل فين؟"
)
