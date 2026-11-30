"""Azure TTS provider against a MOCKED transport (no network, no key)."""

import httpx
import pytest

from app.core.errors import ExternalServiceError, ServiceNotConfiguredError
from app.speech.tts.azure import AzureTTS, build_ssml
from app.speech.tts.base import VOICES


def _azure(handler):
    return AzureTTS("k", "westeurope", transport=httpx.MockTransport(handler))


async def test_streams_pcm_with_ssml_and_headers():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["headers"] = request.headers
        seen["body"] = request.content.decode()
        return httpx.Response(200, content=b"\x00\x01" * 1000)

    chunks = [c async for c in _azure(handler).stream("أهلًا <بيك> & مرحبا", VOICES["male"])]
    assert b"".join(chunks) == b"\x00\x01" * 1000
    assert seen["url"] == "https://westeurope.tts.speech.microsoft.com/cognitiveservices/v1"
    assert seen["headers"]["x-microsoft-outputformat"] == "raw-24khz-16bit-mono-pcm"
    assert seen["headers"]["ocp-apim-subscription-key"] == "k"
    assert 'name="ar-EG-ShakirNeural"' in seen["body"]
    assert "&lt;بيك&gt; &amp;" in seen["body"]  # user text cannot inject SSML


def test_ssml_locale():
    assert 'xml:lang="ar-EG"' in build_ssml("x", VOICES["female"])


@pytest.mark.parametrize(
    "status,error",
    [(401, ServiceNotConfiguredError), (429, ExternalServiceError), (500, ExternalServiceError)],
)
async def test_errors(status, error):
    with pytest.raises(error):
        [c async for c in _azure(lambda r: httpx.Response(status)).stream("x", VOICES["female"])]


def test_missing_key_or_region():
    with pytest.raises(ServiceNotConfiguredError):
        AzureTTS(None, "westeurope")
    with pytest.raises(ServiceNotConfiguredError):
        AzureTTS("k", None)
