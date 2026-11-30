"""REAL integration tests: these call external services and need credentials.

Excluded from the default run. Run explicitly with `pytest -m live`.
"""

import asyncio
import os
from pathlib import Path

import pytest

from app.core.config import get_settings

pytestmark = pytest.mark.live


@pytest.fixture(autouse=True)
def _real_settings():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


async def test_live_claude_streams_egyptian_reply():
    if not os.environ.get("ANTHROPIC_API_KEY"):
        pytest.skip("ANTHROPIC_API_KEY not set")
    from app.agents.llm import ClaudeLLM
    from app.agents.tools import TOOL_DEFINITIONS

    deltas = []

    async def on_text(t):
        deltas.append(t)

    llm = ClaudeLLM(get_settings())
    result = await llm.stream_turn(
        [{"role": "user", "content": "الشحن للإسكندرية بياخد قد إيه وبكام؟"}],
        TOOL_DEFINITIONS,
        on_text,
    )
    await llm.aclose()
    assert result.stop_reason in ("end_turn", "tool_use")
    assert deltas and "75" in result.text


async def test_live_groq_transcribes_wav():
    path = os.environ.get("LIVE_STT_WAV")
    if not os.environ.get("GROQ_API_KEY") or not path:
        pytest.skip("GROQ_API_KEY and LIVE_STT_WAV (path to an Arabic 16-bit WAV) required")
    from app.speech.stt import create_stt_provider
    from app.utils.audio import wav_to_pcm16

    data = await asyncio.to_thread(Path(path).read_bytes)
    stt = create_stt_provider(get_settings())
    result = await stt.transcribe(data, wav_to_pcm16(data).duration_s)
    await stt.aclose()
    assert result.text
