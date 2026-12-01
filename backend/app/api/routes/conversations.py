from __future__ import annotations

import base64
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, File, UploadFile, status

from app.api.deps import get_service, rate_limit_turns
from app.core.errors import NotFoundError
from app.core.security import client_owner, require_api_key
from app.schemas.conversation import (
    ConfirmActionRequest,
    ConversationDetail,
    ConversationOut,
    CreateConversationRequest,
    SetVoiceRequest,
    TextTurnRequest,
    TurnResponse,
)
from app.services.conversation_service import ConversationService, InvalidAudioError
from app.speech.tts.base import OUTPUT_SAMPLE_RATE
from app.utils.audio import pcm16_to_wav

router = APIRouter(
    prefix="/api/v1/conversations", tags=["conversations"], dependencies=[Depends(require_api_key)]
)

MAX_UPLOAD_BYTES = 5 * 1024 * 1024


async def collect_turn(
    events: AsyncIterator[dict[str, Any]], include_audio: bool = False
) -> TurnResponse:
    """Fold the streaming event sequence into one REST response."""
    out: dict[str, Any] = {"reply": "", "clauses": [], "errors": []}
    pcm = bytearray()
    async for event in events:
        kind = event["type"]
        if kind == "audio_chunk":
            if include_audio:
                pcm.extend(event["data"])
            continue
        if kind == "tts_error":
            out["errors"].append({"code": event["code"], "message_ar": "تعذر توليد الصوت."})
        if kind == "transcript":
            out["transcript"] = event["text"]
        elif kind == "clause":
            out["clauses"].append(event["text"])
        elif kind == "final":
            out["reply"] = event["text"]
        elif kind == "no_speech":
            out["no_speech"] = True
        elif kind == "error":
            out["errors"].append({"code": event["code"], "message_ar": event["message_ar"]})
        elif kind == "turn_complete":
            out.update(
                {
                    k: event.get(k)
                    for k in (
                        "turn_id",
                        "intent",
                        "dialect",
                        "pending_action",
                        "escalation",
                        "customer_profile",
                    )
                }
            )
            out["metrics"] = event["metrics"]
            out["voice"] = event.get("voice")
    if include_audio and pcm:
        out["audio_wav_base64"] = base64.b64encode(
            pcm16_to_wav(bytes(pcm), OUTPUT_SAMPLE_RATE)
        ).decode("ascii")
    return TurnResponse(**out)


@router.post(
    "",
    response_model=ConversationOut,
    status_code=status.HTTP_201_CREATED,
    summary="Start a conversation",
)
async def create_conversation(
    body: CreateConversationRequest | None = None,
    service: ConversationService = Depends(get_service),
    owner: str | None = Depends(client_owner),
) -> dict[str, Any]:
    return await service.create_conversation(body.voice if body else None, owner=owner)


@router.get(
    "", response_model=list[ConversationOut], summary="List this browser's recent conversations"
)
async def list_conversations(
    limit: int = 50,
    service: ConversationService = Depends(get_service),
    owner: str | None = Depends(client_owner),
) -> list[dict[str, Any]]:
    return await service.store.list_conversations(min(max(limit, 1), 200), owner=owner)


@router.get(
    "/{conversation_id}",
    response_model=ConversationDetail,
    summary="Conversation history and agent memory",
)
async def get_conversation(
    conversation_id: str,
    service: ConversationService = Depends(get_service),
    owner: str | None = Depends(client_owner),
) -> dict[str, Any]:
    conversation = await service.require_conversation(conversation_id)
    if conversation.get("owner") and conversation["owner"] != owner:
        # Another browser's transcript: answer as if it did not exist.
        raise NotFoundError(f"conversation {conversation_id} not found")
    state = await service.agent_state(conversation_id)
    return {
        **conversation,
        "messages": await service.store.get_messages(conversation_id),
        "customer_profile": state.get("customer_profile", {}),
        "pending_action": state.get("pending_action"),
    }


@router.put(
    "/{conversation_id}/voice",
    response_model=ConversationOut,
    summary="Select the agent voice for this conversation",
)
async def set_voice(
    conversation_id: str, body: SetVoiceRequest, service: ConversationService = Depends(get_service)
) -> dict[str, Any]:
    await service.require_conversation(conversation_id)
    await service.store.set_voice(conversation_id, body.voice)
    return await service.require_conversation(conversation_id)


@router.post(
    "/{conversation_id}/messages",
    response_model=TurnResponse,
    dependencies=[Depends(rate_limit_turns)],
    summary="Send a text message to the agent",
)
async def text_turn(
    conversation_id: str,
    body: TextTurnRequest,
    include_audio: bool = False,
    service: ConversationService = Depends(get_service),
) -> TurnResponse:
    return await collect_turn(service.run_turn(conversation_id, text=body.text), include_audio)


@router.post(
    "/{conversation_id}/audio",
    response_model=TurnResponse,
    dependencies=[Depends(rate_limit_turns)],
    summary="Send a spoken utterance (16-bit PCM WAV) and get the agent's reply",
)
async def audio_turn(
    conversation_id: str,
    audio: UploadFile = File(..., description="16-bit PCM WAV, mono or stereo"),
    include_audio: bool = False,
    service: ConversationService = Depends(get_service),
) -> TurnResponse:
    data = await audio.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise InvalidAudioError("upload too large")
    pcm = service.decode_audio(wav=data)
    return await collect_turn(service.run_turn(conversation_id, audio=pcm), include_audio)


@router.post(
    "/{conversation_id}/actions/confirm",
    response_model=TurnResponse,
    dependencies=[Depends(rate_limit_turns)],
    summary="Approve or reject the pending email/Telegram action",
)
async def confirm_action(
    conversation_id: str,
    body: ConfirmActionRequest,
    service: ConversationService = Depends(get_service),
) -> TurnResponse:
    await service.require_conversation(conversation_id)
    state = await service.agent_state(conversation_id)
    if not state.get("pending_action"):
        raise NotFoundError("no pending action for this conversation")
    return await collect_turn(service.run_turn(conversation_id, decision=body.decision))
