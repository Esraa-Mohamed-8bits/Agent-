"""Voice catalog, previews and standalone speech synthesis."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import get_service, rate_limit_turns
from app.core.errors import NotFoundError
from app.core.security import require_api_key
from app.schemas.conversation import SynthesizeRequest, VoiceOut
from app.services.conversation_service import ConversationService
from app.speech.tts.base import OUTPUT_SAMPLE_RATE, PREVIEW_TEXT, VOICES
from app.utils.audio import pcm16_to_wav

router = APIRouter(prefix="/api/v1", tags=["voices"], dependencies=[Depends(require_api_key)])
_WAV = "audio/wav"


@router.get("/voices", response_model=list[VoiceOut], summary="Available agent voices")
async def list_voices() -> list[dict[str, Any]]:
    return [vars(v) for v in VOICES.values()]


@router.get(
    "/voices/{voice_id}/preview",
    response_class=Response,
    responses={200: {"content": {_WAV: {}}}},
    summary="Short spoken sample (cached)",
)
async def preview_voice(
    voice_id: str, request: Request, service: ConversationService = Depends(get_service)
) -> Response:
    if voice_id not in VOICES:
        raise NotFoundError(f"unknown voice {voice_id}")
    cache: dict[str, bytes] = request.app.state.voice_previews
    locks: dict[str, asyncio.Lock] = request.app.state.voice_preview_locks
    async with locks.setdefault(voice_id, asyncio.Lock()):
        if voice_id not in cache:
            pcm = await service.synthesize(PREVIEW_TEXT, voice_id)
            cache[voice_id] = pcm16_to_wav(pcm, OUTPUT_SAMPLE_RATE)
    return Response(
        cache[voice_id], media_type=_WAV, headers={"Cache-Control": "public, max-age=86400"}
    )


@router.post(
    "/tts/synthesize",
    response_class=Response,
    dependencies=[Depends(rate_limit_turns)],
    responses={200: {"content": {_WAV: {}}}},
    summary="Synthesize Arabic speech (WAV)",
)
async def synthesize(
    body: SynthesizeRequest, service: ConversationService = Depends(get_service)
) -> Response:
    pcm = await service.synthesize(body.text, body.voice)
    return Response(pcm16_to_wav(pcm, OUTPUT_SAMPLE_RATE), media_type=_WAV)
