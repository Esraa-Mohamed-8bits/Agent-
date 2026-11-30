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
from app.speech.tts.base import TTSProvider, Voice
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
    ) -> None:
        self._tts = tts
        self.voice = voice
        self._active_voice = voice
        self.used_fallback_voice = False
        self._emit = emit
        self._hedge_after_s = hedge_after_s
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

            try:
                async for chunk in hedged_stream(
                    self._tts,
                    text,
                    primary,
                    self._hedge_after_s,
                    hedge_voice=backup,
                    on_winner=on_winner,
                ):
                    audio.put_nowait(chunk)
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
