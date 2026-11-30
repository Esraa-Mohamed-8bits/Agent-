"""Groq STT client tests against a MOCKED HTTP transport (no network)."""

import httpx
import pytest

from app.core.errors import ExternalServiceError, ServiceNotConfiguredError
from app.speech.stt.groq_whisper import GroqWhisperSTT


def _client(handler, key="test-key"):
    return GroqWhisperSTT(key, "whisper-large-v3-turbo", transport=httpx.MockTransport(handler))


async def test_sends_arabic_multipart_request_and_parses_text():
    seen = {}

    def handler(request: httpx.Request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = request.content
        return httpx.Response(200, json={"text": " عايز أعرف الأوردر فين "})

    stt = _client(handler)
    result = await stt.transcribe(b"RIFF....WAVE", 1.5)
    assert seen["url"].endswith("/openai/v1/audio/transcriptions")
    assert seen["auth"] == "Bearer test-key"
    assert b'name="language"\r\n\r\nar' in seen["body"]
    assert b"whisper-large-v3-turbo" in seen["body"]
    assert result.text == "عايز أعرف الأوردر فين" and result.provider == "groq"
    await stt.aclose()


@pytest.mark.parametrize(
    "status,error",
    [(401, ServiceNotConfiguredError), (500, ExternalServiceError), (429, ExternalServiceError)],
)
async def test_error_statuses_map_to_typed_errors(status, error):
    stt = _client(lambda r: httpx.Response(status, json={"error": "x"}))
    with pytest.raises(error):
        await stt.transcribe(b"x", 1.0)


async def test_network_failure_maps_to_external_error():
    def handler(request):
        raise httpx.ConnectError("boom")

    with pytest.raises(ExternalServiceError):
        await _client(handler).transcribe(b"x", 1.0)


async def test_missing_key_is_not_configured():
    with pytest.raises(ServiceNotConfiguredError):
        await _client(lambda r: httpx.Response(200), key=None).transcribe(b"x", 1.0)
