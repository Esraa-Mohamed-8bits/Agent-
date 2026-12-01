"""Settings must load from the shipped .env.example and from realistic filled-in values.

Regression: list settings written comma-separated in .env (CORS_ORIGINS=a,b)
crashed startup, because pydantic-settings JSON-decoded them before our
validators ran. The tests never read a .env file, so this was only found on a
user's machine.
"""

from pathlib import Path

import pytest

from app.core.config import Settings

ENV_EXAMPLE = Path(__file__).resolve().parents[3] / ".env.example"


@pytest.fixture(autouse=True)
def _isolate_env(monkeypatch):
    # conftest sets some variables to "" for safety; clear list-type ones so the file is read.
    for name in (
        "CORS_ORIGINS",
        "EMAIL_ALLOWED_DOMAINS",
        "GROQ_FALLBACK_MODELS",
        "TELEGRAM_ALLOWED_CHAT_IDS",
        "API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)


def test_shipped_env_example_loads():
    settings = Settings(_env_file=ENV_EXAMPLE)
    assert settings.cors_origins == ["http://localhost:5173", "http://localhost:8080"]
    assert settings.groq_fallback_models == ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]
    assert settings.email_allowed_domains == []
    assert settings.telegram_allowed_chat_ids == []


def test_filled_in_env_file(tmp_path):
    env = tmp_path / ".env"
    env.write_text(
        ENV_EXAMPLE.read_text(encoding="utf-8")
        .replace("TELEGRAM_ALLOWED_CHAT_IDS=", "TELEGRAM_ALLOWED_CHAT_IDS=111111111, -100222222222")
        .replace("EMAIL_ALLOWED_DOMAINS=", "EMAIL_ALLOWED_DOMAINS=gmail.com,example.com")
        .replace(
            "CORS_ORIGINS=http://localhost:5173,http://localhost:8080",
            "CORS_ORIGINS=https://demo-8000.app.github.dev",
        ),
        encoding="utf-8",
    )
    settings = Settings(_env_file=env)
    assert settings.telegram_allowed_chat_ids == [111111111, -100222222222]
    assert settings.email_allowed_domains == ["gmail.com", "example.com"]
    assert settings.cors_origins == ["https://demo-8000.app.github.dev"]


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("a.com,b.com", ["a.com", "b.com"]),
        (" a.com , b.com ", ["a.com", "b.com"]),
        ('["a.com", "b.com"]', ["a.com", "b.com"]),  # JSON form still accepted
    ],
)
def test_list_formats_from_environment(monkeypatch, raw, expected):
    monkeypatch.setenv("EMAIL_ALLOWED_DOMAINS", raw)
    assert Settings(_env_file=None).email_allowed_domains == expected


def test_integration_gaps_name_missing_variables_only():
    from app.core.config import Settings

    empty = Settings(_env_file=None)
    gaps = empty.integration_gaps()
    assert gaps["email"] == [
        "GMAIL_CLIENT_ID",
        "GMAIL_CLIENT_SECRET",
        "GMAIL_REFRESH_TOKEN",
        "GMAIL_SENDER",
    ]
    assert gaps["telegram"] == ["TELEGRAM_BOT_TOKEN", "TELEGRAM_ALLOWED_CHAT_IDS"]

    smtp_but_gmail_selected = Settings(
        _env_file=None, smtp_username="me@gmail.com", smtp_password="app-password"
    )
    assert smtp_but_gmail_selected.integration_gaps()["email"][0].startswith("EMAIL_PROVIDER=smtp")

    ready = Settings(
        _env_file=None,
        email_provider="smtp",
        smtp_username="me@gmail.com",
        smtp_password="app-password",
        telegram_bot_token="123:abc",
        telegram_allowed_chat_ids="111",
    )
    assert ready.integration_gaps() == {"email": [], "telegram": []}
    assert "app-password" not in str(ready.integration_gaps())
