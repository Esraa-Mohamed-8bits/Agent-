"""Streaming speech output: hedged synthesis plus ordered, concurrent clause playback.

* **Hedging.** If a clause has produced no audio after `hedge_after_s`, a second
  identical request starts, and the first one to produce audio wins (the other
  is cancelled). The free edge-tts endpoint showed multi-second tail
  latencies (measured: 6–16 s outliers), and hedging bounds them.
* **Ordering.** Clauses are synthesised concurrently (up to `max_parallel`), so
  clause n+1 is ready while clause n plays. Audio is still emitted strictly in
  clause order.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from app.core.errors import NeurovaError
from app.core.logging import log_event
from app.speech.tts.base import OUTPUT_SAMPLE_RATE, TTSProvider, Voice
from app.utils.text_chunker import speakable

logger = logging.getLogger(__name__)

_END = object()


async def hedged_stream(
    tts: TTSProvider,
    text: str,
    voice: Voice,
    hedge_after_s: float | None,
    *,
    hedge_voice: Voice | None = None,
    on_winner: Callable[[int], None] | None = None,
) -> AsyncIterator[bytes]:
    """Yield the audio of whichever attempt produces its first chunk first.

    The hedge (second) attempt uses `hedge_voice` when given: a duplicate request
    to a voice that is in a slow period tends to be slow as well.
    """
    queues: list[asyncio.Queue[Any]] = []
    tasks: list[asyncio.Task[None]] = []
    first_chunk: asyncio.Queue[int] = asyncio.Queue()

    def start_attempt() -> None:
        index = len(queues)
        queue: asyncio.Queue[Any] = asyncio.Queue()
        queues.append(queue)

        attempt_voice = hedge_voice if (index > 0 and hedge_voice is not None) else voice

        async def run() -> None:
            announced = False
            try:
                async for chunk in tts.stream(text, attempt_voice):
                    if not announced:
                        announced = True
                        first_chunk.put_nowait(index)
                    queue.put_nowait(chunk)
                queue.put_nowait(_END)
            except Exception as exc:  # delivered to the consumer of this attempt
                queue.put_nowait(exc)
                if not announced:
                    first_chunk.put_nowait(-1 - index)  # signals a failed attempt

        tasks.append(asyncio.create_task(run()))

    try:
        start_attempt()
        winner: int | None = None
        failures = 0
        while winner is None:
            timeout = hedge_after_s if (len(tasks) == 1 and hedge_after_s is not None) else None
            try:
                signal = await asyncio.wait_for(first_chunk.get(), timeout)
            except TimeoutError:
                log_event(logger, "tts_hedge_started", chars=len(text))
                start_attempt()
                continue
            if signal >= 0:
                winner = signal
                break
            failures += 1
            if failures >= len(tasks):
                if len(tasks) == 1 and hedge_after_s is not None:
                    start_attempt()  # the only attempt failed: hedge immediately
                    continue
                failed = queues[-1 - signal].get_nowait()
                raise failed
        for i, task in enumerate(tasks):
            if i != winner:
                task.cancel()
        if on_winner is not None:
            on_winner(winner)
        queue = queues[winner]
        while True:
            item = await queue.get()
            if item is _END:
                return
            if isinstance(item, Exception):
                raise item
            yield item
    finally:
        for task in tasks:
            task.cancel()
        for task in tasks:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task


_SAMPLE_BYTES = 2
_SILENCE_AMPLITUDE = 300  # |sample| below this counts as silence (~ -40 dBFS)


def pause_after(text: str) -> float:
    """Natural pause (seconds) to keep after a clause, from its final punctuation."""
    end = text.rstrip()[-1:] if text.strip() else ""
    if end in ".!?؟…":
        return 0.30
    if end in "،,;؛:":
        return 0.15
    return 0.10


class SilenceTrimmer:
    """Streams PCM16 while trimming a clause's leading and trailing silence.

    Measured: each edge-tts clause carries ~0.2 s of leading and ~0.95 s of trailing
    silence, so consecutive clauses were separated by ~1.15 s of dead air. Leading
    silence is cut to `lead_s`; trailing silence is held back and replaced by
    `tail_s` (a natural pause) when the clause ends.
    """

    def __init__(self, sample_rate: int, lead_s: float = 0.03, tail_s: float = 0.15) -> None:
        self._rate = sample_rate
        self._lead = int(lead_s * sample_rate) * _SAMPLE_BYTES
        self._tail = int(tail_s * sample_rate) * _SAMPLE_BYTES
        self._started = False
        self._pending = b""  # bytes after the last loud sample (maybe trailing silence)
        self._odd = b""

    def _loud_positions(self, data: bytes) -> tuple[int | None, int | None]:
        first = last = None
        view = memoryview(data).cast("h")
        for i, value in enumerate(view):
            if value > _SILENCE_AMPLITUDE or value < -_SILENCE_AMPLITUDE:
                if first is None:
                    first = i
                last = i
        return (None, None) if first is None else (first * 2, last * 2 + 2)

    def feed(self, chunk: bytes) -> bytes:
        data = self._odd + chunk
        cut = len(data) - len(data) % _SAMPLE_BYTES
        data, self._odd = self._pending + data[:cut], data[cut:]
        first, end = self._loud_positions(data)
        if first is None or end is None:
            # Only silence so far. Before speech starts keep just the lead-in;
            # after it, hold everything (it may be a pause inside the clause).
            self._pending = data[len(data) - self._lead :] if not self._started else data
            return b""
        if not self._started:
            self._started = True
            start = max(0, first - self._lead)
            data, end = data[start:], end - start
        out, self._pending = data[:end], data[end:]
        return out

    def finish(self) -> bytes:
        """End of clause: emit a natural pause instead of the held-back silence."""
        if not self._started:
            return b""
        tail = self._pending[: self._tail]
        return tail + b"\x00" * (self._tail - len(tail))


class SpeechPipeline:
    """Synthesises submitted clauses concurrently and emits audio events in order."""

    def __init__(
        self,
        tts: TTSProvider,
        voice: Voice,
        emit: Callable[[dict[str, Any]], Awaitable[None]],
        *,
        max_parallel: int = 2,
        hedge_after_s: float | None = 0.8,
        on_first_audio: Callable[[], None] | None = None,
        trim_silence: bool = True,
    ) -> None:
        self._tts = tts
        self.voice = voice
        self._active_voice = voice
        self.used_fallback_voice = False
        self._emit = emit
        self._hedge_after_s = hedge_after_s
        self._trim_silence = trim_silence
        self._semaphore = asyncio.Semaphore(max_parallel)
        self._on_first_audio = on_first_audio
        self._clauses: asyncio.Queue[tuple[int, asyncio.Queue[Any]] | None] = asyncio.Queue()
        self._producers: list[asyncio.Task[None]] = []
        self._emitter = asyncio.create_task(self._emit_in_order())
        self.failed = False

    def submit(self, index: int, text: str) -> None:
        audio: asyncio.Queue[Any] = asyncio.Queue()
        self._clauses.put_nowait((index, audio))
        self._producers.append(asyncio.create_task(self._produce(speakable(text), audio)))

    async def _produce(self, text: str, audio: asyncio.Queue[Any]) -> None:
        async with self._semaphore:
            primary = self._active_voice
            backup = primary.fallback() if primary is self.voice else None

            def on_winner(index: int) -> None:
                if index > 0 and backup is not None and self._active_voice is self.voice:
                    # Keep the backup voice for the rest of this reply (no accent flip-flop).
                    self._active_voice = backup
                    self.used_fallback_voice = True
                    log_event(
                        logger,
                        "tts_voice_fallback",
                        voice=self.voice.id,
                        fallback=backup.provider_voice,
                    )

            trimmer = (
                SilenceTrimmer(OUTPUT_SAMPLE_RATE, tail_s=pause_after(text))
                if self._trim_silence
                else None
            )
            try:
                async for chunk in hedged_stream(
                    self._tts,
                    text,
                    primary,
                    self._hedge_after_s,
                    hedge_voice=backup,
                    on_winner=on_winner,
                ):
                    out = trimmer.feed(chunk) if trimmer else chunk
                    if out:
                        audio.put_nowait(out)
                if trimmer and (tail := trimmer.finish()):
                    audio.put_nowait(tail)
                audio.put_nowait(_END)
            except Exception as exc:
                audio.put_nowait(exc)

    async def _emit_in_order(self) -> None:
        first = True
        while (item := await self._clauses.get()) is not None:
            index, audio = item
            started = False
            while True:
                chunk = await audio.get()
                if chunk is _END:
                    break
                if isinstance(chunk, Exception):
                    if not self.failed:
                        self.failed = True
                        code = chunk.code if isinstance(chunk, NeurovaError) else "tts_error"
                        log_event(logger, "tts_failed", logging.WARNING, clause=index, code=code)
                        await self._emit({"type": "tts_error", "index": index, "code": code})
                    break
                if not started:
                    started = True
                    await self._emit({"type": "audio_start", "index": index})
                if first:
                    first = False
                    if self._on_first_audio:
                        self._on_first_audio()
                await self._emit({"type": "audio_chunk", "index": index, "data": chunk})
            if started:
                await self._emit({"type": "audio_end", "index": index})

    async def finish(self) -> None:
        """Wait until every submitted clause has been emitted."""
        self._clauses.put_nowait(None)
        await self._emitter

    async def cancel(self) -> None:
        for task in [*self._producers, self._emitter]:
            task.cancel()
        for task in [*self._producers, self._emitter]:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
