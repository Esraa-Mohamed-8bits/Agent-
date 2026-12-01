"""Runs one conversational turn end to end and emits a stream of events.

    audio ─► silence gate ─► STT ─► LangGraph agent (streaming) ─► clause chunker ─► events
                                                                        └─► (TTS, Phase 4)

The same event stream drives the WebSocket (real time) and the REST
endpoints (collected into one JSON response), so both paths share one tested
implementation. Turns in one conversation are serialised with a per-
conversation lock. Cancelling the consumer (barge-in) cancels the LLM
stream too.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver

from app.agents.graph import ActionExecutor, AgentDeps, build_graph
from app.agents.llm import LLM
from app.agents.tools import EscalationSink
from app.core.config import Settings
from app.core.errors import NotFoundError, ServiceNotConfiguredError, SiraError
from app.core.logging import log_event
from app.memory.store import ConversationStore
from app.speech.stt.base import STTProvider, Transcription
from app.speech.tts.base import VOICES, TTSProvider
from app.speech.tts.pipeline import SpeechPipeline, hedged_stream
from app.utils import latency as lt
from app.utils.arabic import normalize_spoken_order_ids
from app.utils.audio import (
    AudioFormatError,
    PcmAudio,
    has_speech_energy,
    pcm16_to_wav,
    wav_to_pcm16,
)
from app.utils.text_chunker import ClauseChunker, sanitize_for_speech, speakable

logger = logging.getLogger(__name__)

Event = dict[str, Any]


class InvalidAudioError(SiraError):
    status_code = 422
    code = "invalid_audio"
    message_ar = "الصوت المرسل مش واضح أو بصيغة مش مدعومة."


class ConversationService:
    def __init__(
        self,
        *,
        settings: Settings,
        store: ConversationStore,
        stt: STTProvider,
        llm: LLM,
        actions: ActionExecutor,
        latency_stats: lt.LatencyStats,
        escalations: EscalationSink | None = None,
        tts: TTSProvider | None = None,
    ) -> None:
        self.settings = settings
        self.tts = tts
        self.store = store
        self.stt = stt
        self.llm = llm
        self.latency_stats = latency_stats
        self.deps = AgentDeps(
            llm=llm,
            actions=actions,
            escalations=escalations or store,
            history_max_turns=settings.history_max_turns,
        )
        self.graph = build_graph(InMemorySaver())
        self._locks: dict[str, asyncio.Lock] = {}

    # ─── Conversations ────────────────────────────────────────────────────

    async def create_conversation(
        self, voice: str | None = None, owner: str | None = None
    ) -> dict[str, Any]:
        return await self.store.create_conversation(
            voice or self.settings.default_voice, owner=owner
        )

    async def require_conversation(self, conversation_id: str) -> dict[str, Any]:
        conversation = await self.store.get_conversation(conversation_id)
        if conversation is None:
            raise NotFoundError(f"conversation {conversation_id} not found")
        return conversation

    async def agent_state(self, conversation_id: str) -> dict[str, Any]:
        snapshot = await self.graph.aget_state(self._config(conversation_id))
        return snapshot.values or {}

    def _config(self, conversation_id: str) -> dict[str, Any]:
        return {"configurable": {"thread_id": conversation_id, "deps": self.deps}}

    # ─── Speech ───────────────────────────────────────────────────────────

    def decode_audio(self, *, wav: bytes | None = None, pcm16: bytes | None = None) -> PcmAudio:
        try:
            audio = wav_to_pcm16(wav) if wav is not None else PcmAudio(pcm16 or b"", 16_000)
        except AudioFormatError as exc:
            raise InvalidAudioError(str(exc)) from exc
        if audio.duration_s > self.settings.max_audio_seconds:
            raise InvalidAudioError(f"audio longer than {self.settings.max_audio_seconds}s")
        return audio

    async def transcribe(self, audio: PcmAudio) -> Transcription | None:
        """Return None when the audio contains no speech (no STT call is made)."""
        if not has_speech_energy(audio):
            return None
        wav = pcm16_to_wav(audio.pcm16, audio.sample_rate)
        return await self.stt.transcribe(wav, audio.duration_s)

    # ─── Turns ────────────────────────────────────────────────────────────

    async def run_turn(
        self,
        conversation_id: str,
        *,
        text: str | None = None,
        audio: PcmAudio | None = None,
        decision: str | None = None,
    ) -> AsyncIterator[Event]:
        await self.require_conversation(conversation_id)
        lock = self._locks.setdefault(conversation_id, asyncio.Lock())
        async with lock:
            async for event in self._run_turn_locked(conversation_id, text, audio, decision):
                yield event

    async def _run_turn_locked(
        self, conversation_id: str, text: str | None, audio: PcmAudio | None, decision: str | None
    ) -> AsyncIterator[Event]:
        """Run the turn in a background task and yield its events in order.

        The agent stream and the speech pipeline both feed one queue. Closing
        this generator (barge-in, disconnect) cancels the LLM stream and every
        TTS request.
        """
        out: asyncio.Queue[Any] = asyncio.Queue()
        conversation = await self.require_conversation(conversation_id)
        voice = VOICES.get(conversation["voice"], VOICES[self.settings.default_voice])
        tracker = lt.LatencyTracker(f"turn_{uuid.uuid4().hex[:10]}")
        tracker.mark(lt.AUDIO_RECEIVED)
        speech: SpeechPipeline | None = None

        async def emit(event: Event) -> None:
            await out.put(event)

        async def drive() -> None:
            nonlocal speech
            try:
                if self.tts is not None:
                    speech = SpeechPipeline(
                        self.tts,
                        voice,
                        emit,
                        hedge_after_s=self.settings.tts_hedge_after_s,
                        on_first_audio=lambda: tracker.mark(lt.TTS_FIRST_AUDIO),
                    )
                await self._drive_turn(
                    conversation_id, text, audio, decision, tracker, emit, speech
                )
            except SiraError as exc:
                await emit({"type": "error", "code": exc.code, "message_ar": exc.message_ar})
                await emit({"type": "state", "state": "idle"})
            finally:
                await out.put(_DONE)

        task = asyncio.create_task(drive())
        try:
            while (event := await out.get()) is not _DONE:
                if event["type"] == "audio_chunk":
                    tracker.mark(lt.AUDIO_FIRST_BYTE_SENT)
                yield event
            await task
        finally:
            if not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
            if speech is not None:
                await speech.cancel()

    async def _drive_turn(
        self,
        conversation_id: str,
        text: str | None,
        audio: PcmAudio | None,
        decision: str | None,
        tracker: lt.LatencyTracker,
        emit: Callable[[Event], Awaitable[None]],
        speech: SpeechPipeline | None,
    ) -> None:
        turn_id = tracker.turn_id
        await emit({"type": "state", "state": "processing", "turn_id": turn_id})

        transcript_meta: dict[str, Any] = {}
        if audio is not None:
            transcription = await self.transcribe(audio)
            tracker.mark(lt.STT_DONE)
            if transcription is None or not transcription.text:
                await emit({"type": "no_speech", "turn_id": turn_id})
                await emit({"type": "state", "state": "idle"})
                return
            text = normalize_spoken_order_ids(transcription.text)
            transcript_meta = {
                "stt_provider": transcription.provider,
                "audio_seconds": round(transcription.audio_seconds, 2),
            }
            await emit({"type": "transcript", "text": text, "turn_id": turn_id})

        text = (text or "").strip()[: self.settings.max_text_chars]
        if text:
            await self.store.add_message(conversation_id, "user", text, transcript_meta or None)

        chunker = ClauseChunker()
        clause_index = 0
        final_text = ""

        async def release(clause: str) -> None:
            nonlocal clause_index
            tracker.mark(lt.FIRST_CLAUSE_READY)
            await emit({"type": "clause", "index": clause_index, "text": clause})
            if speech is not None:
                speech.submit(clause_index, clause)
            clause_index += 1

        async for event in self.graph.astream(
            {"user_text": text, "confirm_decision": decision},
            self._config(conversation_id),
            stream_mode="custom",
        ):
            kind = event.get("type")
            if kind == "text_delta":
                tracker.mark(lt.LLM_FIRST_TOKEN)
                await emit(event)
                for clause in chunker.feed(event["text"]):
                    await release(clause)
            elif kind == "final":
                tracker.mark(lt.LLM_DONE)
                remaining = chunker.flush()
                if clause_index == 0 and not remaining:
                    # Nothing was streamed (e.g. validation fallback): speak the final text.
                    remaining = [event["text"]]
                for clause in remaining:
                    await release(clause)
                final_text = event["text"]
                await emit(event)
            else:
                await emit(event)

        if speech is not None:
            await speech.finish()

        state = await self.agent_state(conversation_id)
        tracker.mark(lt.TURN_DONE)
        stages = tracker.stages()
        self.latency_stats.add(stages)
        await self.store.add_message(
            conversation_id,
            "assistant",
            final_text,
            {"intent": state.get("intent"), "dialect": state.get("dialect"), "latency": stages},
        )
        log_event(
            logger,
            "turn_complete",
            conversation_id=conversation_id,
            turn_id=turn_id,
            intent=state.get("intent"),
            dialect=state.get("dialect"),
            **stages,
        )
        await emit(
            {
                "type": "turn_complete",
                "turn_id": turn_id,
                "intent": state.get("intent"),
                "dialect": state.get("dialect"),
                "pending_action": state.get("pending_action"),
                "escalation": state.get("escalation"),
                "customer_profile": state.get("customer_profile", {}),
                "voice": voice_id_of(speech),
                "voice_fallback": bool(speech and speech.used_fallback_voice),
                "models": state.get("models_used", []),
                "metrics": stages,
            }
        )
        await emit({"type": "state", "state": "idle"})

    # ─── Standalone synthesis (REST /tts, voice previews) ─────────────────

    async def synthesize(self, text: str, voice_id: str) -> bytes:
        """Full-utterance PCM16 @ OUTPUT_SAMPLE_RATE (not streamed)."""
        if self.tts is None:
            raise ServiceNotConfiguredError("text-to-speech is not configured")
        voice = VOICES[voice_id]
        # Same spoken form as conversation replies: pronunciation lexicon, order ids.
        spoken = speakable(sanitize_for_speech(text))
        chunks = [
            chunk
            async for chunk in hedged_stream(
                self.tts, spoken, voice, self.settings.tts_hedge_after_s
            )
        ]
        return b"".join(chunks)


_DONE = object()


def voice_id_of(speech: SpeechPipeline | None) -> str | None:
    return speech.voice.id if speech is not None else None
