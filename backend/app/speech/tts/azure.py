"""Azure AI Speech neural TTS (official API) streaming raw PCM over HTTPS."""

from __future__ import annotations

import html
from collections.abc import AsyncIterator

import httpx

from app.core.errors import ExternalServiceError, ServiceNotConfiguredError
from app.speech.tts.base import Voice
from app.utils.http import KEEPALIVE

OUTPUT_FORMAT = "raw-24khz-16bit-mono-pcm"


def build_ssml(text: str, voice: Voice) -> str:
    return (
        f'<speak version="1.0" xml:lang="{voice.locale}">'
        f'<voice name="{voice.provider_voice}">{html.escape(text)}</voice></speak>'
    )


class AzureTTS:
    name = "azure"

    def __init__(
        self,
        key: str | None,
        region: str | None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not key or not region:
            raise ServiceNotConfiguredError("AZURE_SPEECH_KEY / AZURE_SPEECH_REGION not set")
        self._client = httpx.AsyncClient(
            limits=KEEPALIVE,
            base_url=f"https://{region}.tts.speech.microsoft.com",
            timeout=httpx.Timeout(15.0, connect=5.0),
            transport=transport,
            headers={
                "Ocp-Apim-Subscription-Key": key,
                "X-Microsoft-OutputFormat": OUTPUT_FORMAT,
                "Content-Type": "application/ssml+xml",
                "User-Agent": "neurova-ai",
            },
        )

    async def stream(self, text: str, voice: Voice) -> AsyncIterator[bytes]:
        try:
            async with self._client.stream(
                "POST", "/cognitiveservices/v1", content=build_ssml(text, voice).encode("utf-8")
            ) as response:
                if response.status_code in (401, 403):
                    raise ServiceNotConfiguredError("Azure Speech key rejected")
                if response.status_code >= 400:
                    raise ExternalServiceError(f"Azure TTS error {response.status_code}")
                async for chunk in response.aiter_bytes():
                    if chunk:
                        yield chunk
        except httpx.HTTPError as exc:
            raise ExternalServiceError(f"Azure TTS request failed: {type(exc).__name__}") from exc

    async def aclose(self) -> None:
        await self._client.aclose()
