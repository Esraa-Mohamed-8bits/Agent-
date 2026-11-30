from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile

from app.api.deps import get_service, rate_limit_turns
from app.core.security import require_api_key
from app.schemas.conversation import TranscriptionResponse
from app.services.conversation_service import ConversationService, InvalidAudioError

router = APIRouter(
    prefix="/api/v1/stt",
    tags=["speech"],
    dependencies=[Depends(require_api_key), Depends(rate_limit_turns)],
)


@router.post(
    "/transcribe",
    response_model=TranscriptionResponse,
    summary="Transcribe Arabic speech (16-bit PCM WAV)",
)
async def transcribe(
    audio: UploadFile = File(...), service: ConversationService = Depends(get_service)
) -> TranscriptionResponse:
    data = await audio.read(5 * 1024 * 1024 + 1)
    if len(data) > 5 * 1024 * 1024:
        raise InvalidAudioError("upload too large")
    pcm = service.decode_audio(wav=data)
    result = await service.transcribe(pcm)
    if result is None:
        return TranscriptionResponse(
            text="",
            provider=service.stt.name,
            model="",
            latency_ms=0.0,
            audio_seconds=round(pcm.duration_s, 2),
            no_speech=True,
        )
    return TranscriptionResponse(
        text=result.text,
        provider=result.provider,
        model=result.model,
        audio_seconds=round(result.audio_seconds, 2),
        latency_ms=result.latency_ms,
    )
