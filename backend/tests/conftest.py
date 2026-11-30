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
):
    os.environ[_var] = ""


@pytest.fixture
def client():
    from app.core.config import get_settings

    get_settings.cache_clear()
    from app.main import create_app

    with TestClient(create_app()) as test_client:
        yield test_client
