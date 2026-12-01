"""Hedged synthesis and ordered playback (SIMULATED TTS with controlled delays)."""

import asyncio

import pytest

from app.core.errors import ExternalServiceError
from app.speech.tts.base import VOICES
from app.speech.tts.pipeline import SpeechPipeline, hedged_stream


class FakeTTS:
    """Each call pops a behaviour: ("ok", delay_before_first_chunk) or ("fail", delay)."""

    name = "fake"

    def __init__(self, *behaviours, default=("ok", 0.0)):
        self.behaviours = list(behaviours)
        self.default = default
        self.calls = []

    async def stream(self, text, voice):
        kind, delay = self.behaviours.pop(0) if self.behaviours else self.default
        self.calls.append(text)
        attempt = len(self.calls)
        await asyncio.sleep(delay)
        if kind == "fail":
            raise ExternalServiceError("boom")
        for i in range(3):
            yield f"{text}|{attempt}|{i}".encode()
            await asyncio.sleep(0)

    async def aclose(self):
        pass


async def _collect(stream):
    return [chunk async for chunk in stream]


async def test_fast_attempt_never_hedges():
    tts = FakeTTS(("ok", 0.0))
    chunks = await _collect(hedged_stream(tts, "x", VOICES["female"], hedge_after_s=0.05))
    assert len(tts.calls) == 1 and chunks[0] == b"x|1|0"


async def test_slow_attempt_is_hedged_and_hedge_wins():
    tts = FakeTTS(("ok", 1.0), ("ok", 0.0))
    started = asyncio.get_running_loop().time()
    chunks = await _collect(hedged_stream(tts, "x", VOICES["male"], hedge_after_s=0.05))
    assert asyncio.get_running_loop().time() - started < 0.5
    assert len(tts.calls) == 2 and all(c.startswith(b"x|2|") for c in chunks)


async def test_failed_attempt_hedges_immediately():
    tts = FakeTTS(("fail", 0.0), ("ok", 0.0))
    chunks = await _collect(hedged_stream(tts, "x", VOICES["female"], hedge_after_s=5.0))
    assert chunks and all(c.startswith(b"x|2|") for c in chunks)


async def test_all_attempts_fail_raises():
    tts = FakeTTS(("fail", 0.0), ("fail", 0.0))
    with pytest.raises(ExternalServiceError):
        await _collect(hedged_stream(tts, "x", VOICES["female"], hedge_after_s=0.05))


async def test_pipeline_emits_in_clause_order_despite_concurrency():
    # Clause 0 is slow, clause 1 fast: playback order must still be 0 then 1.
    tts = FakeTTS(("ok", 0.2), ("ok", 0.0))
    events = []

    async def emit(event):
        events.append(event)

    pipeline = SpeechPipeline(tts, VOICES["female"], emit, hedge_after_s=None, trim_silence=False)
    pipeline.submit(0, "أ")
    pipeline.submit(1, "ب")
    await pipeline.finish()
    order = [(e["type"], e["index"]) for e in events if e["type"] in ("audio_start", "audio_end")]
    assert order == [("audio_start", 0), ("audio_end", 0), ("audio_start", 1), ("audio_end", 1)]
    assert len(tts.calls) == 2  # both started concurrently


async def test_pipeline_reports_tts_error_once_and_continues():
    tts = FakeTTS(("fail", 0.0), ("ok", 0.0))
    events = []

    async def emit(event):
        events.append(event)

    pipeline = SpeechPipeline(tts, VOICES["female"], emit, hedge_after_s=None, trim_silence=False)
    pipeline.submit(0, "أ")
    pipeline.submit(1, "ب")
    await pipeline.finish()
    kinds = [e["type"] for e in events]
    assert kinds.count("tts_error") == 1 and "audio_start" in kinds


async def test_pipeline_cancel_stops_everything():
    tts = FakeTTS(default=("ok", 10.0))
    pipeline = SpeechPipeline(tts, VOICES["female"], lambda e: asyncio.sleep(0), hedge_after_s=None)
    pipeline.submit(0, "أ")
    await asyncio.sleep(0.01)
    await asyncio.wait_for(pipeline.cancel(), 1.0)


class VoiceAwareTTS:
    """SIMULATED: the primary Egyptian voice is 'in a slow period'; others are fast."""

    name = "fake"

    def __init__(self, slow_voices):
        self.slow_voices = set(slow_voices)
        self.calls = []

    async def stream(self, text, voice):
        self.calls.append(voice.provider_voice)
        if voice.provider_voice in self.slow_voices:
            await asyncio.sleep(5)
        yield f"{text}|{voice.provider_voice}".encode()

    async def aclose(self):
        pass


async def test_hedge_uses_same_gender_backup_voice_and_sticks_for_the_reply():
    tts = VoiceAwareTTS({"ar-EG-ShakirNeural"})
    events = []

    async def emit(event):
        events.append(event)

    pipeline = SpeechPipeline(tts, VOICES["male"], emit, hedge_after_s=0.05, trim_silence=False)
    pipeline.submit(0, "أ")
    await asyncio.sleep(0.2)
    pipeline.submit(1, "ب")
    await asyncio.wait_for(pipeline.finish(), 2.0)
    audio = [e["data"] for e in events if e["type"] == "audio_chunk"]
    assert audio == [b"\xd8\xa3|ar-SA-HamedNeural", b"\xd8\xa8|ar-SA-HamedNeural"]
    assert pipeline.used_fallback_voice is True
    assert tts.calls[-1] == "ar-SA-HamedNeural"  # clause 1 went straight to the backup


async def test_no_fallback_when_primary_is_fast():
    tts = VoiceAwareTTS(set())
    pipeline = SpeechPipeline(tts, VOICES["female"], lambda e: asyncio.sleep(0), hedge_after_s=0.5)
    pipeline.submit(0, "أ")
    await pipeline.finish()
    assert tts.calls == ["ar-EG-SalmaNeural"] and pipeline.used_fallback_voice is False
