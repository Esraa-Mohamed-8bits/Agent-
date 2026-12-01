"""Real-time voice channel.

Client → server
  binary frame                       one complete utterance, PCM16 LE, 16 kHz, mono
                                     (the browser's Silero VAD decides where it ends)
  {"type": "user_text", "text"}      typed message
  {"type": "interrupt"}              barge-in: cancel the running turn immediately
  {"type": "confirm_action", "decision": "yes"|"no"}
  {"type": "client_metrics", ...}    client-measured end-to-end latency (logged)
  {"type": "ping"}

Server → client (JSON)
  state · transcript · no_speech · text_delta · clause · tool_call · pending_action ·
  action_result · escalated · final · turn_complete (with per-stage metrics) ·
  interrupted · error · pong
  audio_start {index, sample_rate, format} · <binary PCM16 frames> · audio_end {index} ·
  tts_error (speech failed; text is still delivered)
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from typing import Any

import anyio
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.errors import NeurovaError
from app.core.logging import log_event
from app.core.security import UnauthorizedError, check_api_key, client_key, websocket_api_key
from app.services.conversation_service import ConversationService
from app.speech.tts.base import OUTPUT_SAMPLE_RATE

logger = logging.getLogger(__name__)
router = APIRouter()


@router.websocket("/ws/conversations/{conversation_id}")
async def conversation_socket(websocket: WebSocket, conversation_id: str) -> None:
    service: ConversationService = websocket.app.state.service
    try:
        check_api_key(websocket_api_key(websocket))
        await service.require_conversation(conversation_id)
    except (UnauthorizedError, NeurovaError) as exc:
        await websocket.close(
            code=4401 if isinstance(exc, UnauthorizedError) else 4404, reason=exc.code
        )
        return

    await websocket.accept()
    send_lock = asyncio.Lock()
    current: asyncio.Task[None] | None = None

    async def send(event: dict[str, Any]) -> None:
        async with send_lock:
            if event["type"] == "audio_chunk":
                await websocket.send_bytes(event["data"])
                return
            if event["type"] == "audio_start":
                event = {**event, "sample_rate": OUTPUT_SAMPLE_RATE, "format": "pcm_s16le"}
            await websocket.send_text(json.dumps(event, ensure_ascii=False))

    async def run(**kwargs: Any) -> None:
        try:
            async for event in service.run_turn(conversation_id, **kwargs):
                await send(event)
        except asyncio.CancelledError:
            # The socket may already be closed (client disconnected mid-turn).
            with contextlib.suppress(Exception):
                await send({"type": "interrupted"})
                await send({"type": "state", "state": "idle"})
            raise
        except NeurovaError as exc:
            await send({"type": "error", "code": exc.code, "message_ar": exc.message_ar})
            await send({"type": "state", "state": "idle"})

    async def start(**kwargs: Any) -> None:
        nonlocal current
        try:
            websocket.app.state.turn_limiter.check(client_key(websocket))
        except NeurovaError as exc:
            await send({"type": "error", "code": exc.code, "message_ar": exc.message_ar})
            return
        await cancel_current()
        current = asyncio.create_task(run(**kwargs))

    async def cancel_current() -> None:
        if current is not None and not current.done():
            current.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await current

    await send({"type": "ready", "conversation_id": conversation_id})
    try:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                break
            if message.get("bytes") is not None:
                try:
                    audio = service.decode_audio(pcm16=message["bytes"])
                except NeurovaError as exc:
                    await send({"type": "error", "code": exc.code, "message_ar": exc.message_ar})
                    continue
                await start(audio=audio)
                continue
            try:
                payload = json.loads(message.get("text") or "{}")
            except json.JSONDecodeError:
                await send(
                    {"type": "error", "code": "bad_message", "message_ar": "رسالة غير صالحة."}
                )
                continue
            kind = payload.get("type")
            if (
                kind == "user_text"
                and isinstance(payload.get("text"), str)
                and payload["text"].strip()
            ):
                await start(text=payload["text"])
            elif kind == "interrupt":
                await cancel_current()
            elif kind == "confirm_action" and payload.get("decision") in ("yes", "no"):
                await start(decision=payload["decision"])
            elif kind == "client_metrics":
                log_event(
                    logger,
                    "client_metrics",
                    conversation_id=conversation_id,
                    **{
                        k: v
                        for k, v in payload.items()
                        if k != "type" and isinstance(v, int | float)
                    },
                )
            elif kind == "ping":
                await send({"type": "pong"})
            else:
                await send(
                    {"type": "error", "code": "bad_message", "message_ar": "رسالة غير صالحة."}
                )
    except WebSocketDisconnect:
        pass
    finally:
        # Shielded: if this handler is itself cancelled (server shutdown, a client
        # teardown racing the disconnect message) the running turn must still be
        # cancelled and awaited, not left orphaned without its cleanup.
        with anyio.CancelScope(shield=True):
            await cancel_current()
