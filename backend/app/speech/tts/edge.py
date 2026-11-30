"""edge-tts provider: Microsoft neural voices without an API key.

edge-tts uses the public endpoint behind Microsoft Edge's "Read aloud"
feature. It is **unofficial**: suitable for development and this academic
demo, not for production. The Azure provider serves the same voices through
the official, keyed API. The MP3 stream is decoded to PCM by an `ffmpeg`
subprocess *while it downloads*, so the first audio is available before
synthesis finishes.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import shutil
import ssl
from collections.abc import AsyncIterator

from app.core.errors import ExternalServiceError, ServiceNotConfiguredError
from app.speech.tts.base import OUTPUT_SAMPLE_RATE, Voice

logger = logging.getLogger(__name__)

_READ_CHUNK = 4800  # 100 ms of PCM16 @ 24 kHz


class EdgeTTS:
    name = "edge"

    def __init__(self, rate: str = "+0%") -> None:
        try:
            import edge_tts
            import edge_tts.communicate as communicate
        except ImportError as exc:  # pragma: no cover
            raise ServiceNotConfiguredError("edge-tts is not installed") from exc
        if shutil.which("ffmpeg") is None:
            raise ServiceNotConfiguredError("ffmpeg is required for edge-tts audio decoding")
        # Honour a custom CA bundle (e.g. a TLS-inspecting proxy); verification stays on.
        if bundle := os.environ.get("SSL_CERT_FILE"):
            communicate.SSL_CTX = ssl.create_default_context(cafile=bundle)
        self._edge_tts = edge_tts
        self._rate = rate

    async def stream(self, text: str, voice: Voice) -> AsyncIterator[bytes]:
        """Stream PCM; retry once if the service fails before producing any audio."""
        for attempt in range(2):
            produced = False
            try:
                async for chunk in self._stream_once(text, voice):
                    produced = True
                    yield chunk
                return
            except ExternalServiceError:
                if produced or attempt == 1:
                    raise
                logger.warning("edge-tts failed before audio; retrying once")

    async def _stream_once(self, text: str, voice: Voice) -> AsyncIterator[bytes]:
        process = await asyncio.create_subprocess_exec(
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "mp3",
            "-i",
            "pipe:0",
            "-f",
            "s16le",
            "-ac",
            "1",
            "-ar",
            str(OUTPUT_SAMPLE_RATE),
            "pipe:1",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        assert process.stdin is not None and process.stdout is not None

        async def feed() -> None:
            try:
                communicate = self._edge_tts.Communicate(
                    text, voice.provider_voice, rate=self._rate
                )
                async for message in communicate.stream():
                    if message["type"] == "audio":
                        process.stdin.write(message["data"])
                        await process.stdin.drain()
            finally:
                with contextlib.suppress(Exception):
                    process.stdin.close()

        feeder = asyncio.create_task(feed())
        try:
            while chunk := await process.stdout.read(_READ_CHUNK):
                yield chunk
            await feeder  # surface synthesis errors
        except Exception as exc:
            raise ExternalServiceError(f"TTS failed: {type(exc).__name__}") from exc
        finally:
            if not feeder.done():
                feeder.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await feeder
            if process.returncode is None:
                process.kill()
            with contextlib.suppress(Exception):
                await process.wait()

    async def aclose(self) -> None:
        return None
