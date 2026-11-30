import os

import pytest
from fastapi.testclient import TestClient

# Tests must never pick up a developer's real credentials from .env.
os.environ["ENVIRONMENT"] = "test"
for _var in (
    "ANTHROPIC_API_KEY",
    "GROQ_API_KEY",
    "AZURE_SPEECH_KEY",
    "TELEGRAM_BOT_TOKEN",
    "GMAIL_REFRESH_TOKEN",
    "SMTP_PASSWORD",
    "ELEVENLABS_API_KEY",
    "API_KEY",
):
    os.environ[_var] = ""


class FakeSTT:
    """SIMULATED speech-to-text: returns a fixed transcript."""

    name = "fake"

    def __init__(self, text="عايز أعرف الأوردر NV-10234 فين"):
        self.text = text
        self.calls = 0

    async def transcribe(self, wav_bytes, audio_seconds):
        from app.speech.stt.base import Transcription

        self.calls += 1
        return Transcription(self.text, "fake", "fake", audio_seconds, 1.0, "ar")

    async def aclose(self):
        pass


@pytest.fixture
def make_client(tmp_path):
    """Build a TestClient around the real app with simulated LLM/STT."""
    from app.core.config import get_settings

    clients = []

    def _make(llm, stt=None, actions=None, tts=None, **env):
        for key, value in env.items():
            os.environ[key.upper()] = str(value)
        get_settings.cache_clear()
        from app.main import create_app

        app = create_app(
            llm=llm,
            stt_provider=stt or FakeSTT(),
            actions=actions,
            database_path=str(tmp_path / "test.sqlite3"),
            tts_provider=tts,  # None: no speech output unless a test passes a fake TTS
        )
        client = TestClient(app)
        client.__enter__()
        clients.append((client, env))
        return client

    yield _make
    for client, env in clients:
        client.__exit__(None, None, None)
        for key in env:
            os.environ[key.upper()] = ""
    get_settings.cache_clear()


@pytest.fixture
def client(make_client):
    from tests.fakes import ScriptedLLM

    return make_client(ScriptedLLM())


@pytest.fixture(autouse=True)
def _reset_demo_orders():
    from app.agents.knowledge import reset_demo_orders

    reset_demo_orders()
    yield
    reset_demo_orders()
