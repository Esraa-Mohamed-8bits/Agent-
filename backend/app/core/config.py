"""Application settings loaded exclusively from environment variables / `.env`.

No secret has a real default. Secrets are typed as `SecretStr` so they never
appear in `repr()`, logs or tracebacks.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Lists are written comma-separated in .env (A,B,C). NoDecode stops
# pydantic-settings from JSON-decoding them first; the validators below split them.
CsvStr = Annotated[list[str], NoDecode]
CsvInt = Annotated[list[int], NoDecode]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        env_ignore_empty=True,  # `KEY=` in .env means "not configured", not an empty secret
    )

    # --- Application ---
    app_name: str = "Sira AI"
    environment: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_json: bool = True
    api_key: SecretStr | None = Field(
        default=None, description="If set, required in the X-API-Key header for /api routes."
    )
    cors_origins: CsvStr = ["http://localhost:5173", "http://localhost:8080"]

    # --- LLM ---
    llm_provider: Literal["groq", "anthropic"] = "groq"
    # Chosen from the measured comparison in docs/benchmarks.md.
    groq_llm_model: str = "qwen/qwen3.8-27b"
    # Each Groq model has its own free-tier tokens-per-minute budget; on a rate
    # limit the request moves to the next model (before any text is streamed).
    groq_fallback_models: CsvStr = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]
    # Requested tokens (prompt + this cap) count against the free tier's 200k
    # tokens/day per model (measured), so keep the cap close to real reply sizes.
    groq_max_tokens: int = 300
    anthropic_api_key: SecretStr | None = None
    llm_model: str = "claude-opus-5-5"
    llm_effort: Literal["low", "medium", "high"] = "low"
    llm_max_tokens: int = 1024
    history_max_turns: int = 12

    # --- Speech-to-text ---
    stt_provider: Literal["groq", "azure", "local"] = "groq"
    groq_api_key: SecretStr | None = None
    # Measured on 60 synthetic clips: corpus WER 0.249 vs 0.263 for -turbo (docs/benchmarks.md).
    groq_stt_model: str = "whisper-large-v3"
    local_whisper_model: str = "small"

    # --- Text-to-speech ---
    # edge: free Microsoft neural voices (unofficial endpoint, dev/demo);
    # azure: the same ar-EG voices through the official keyed API.
    tts_provider: Literal["edge", "azure"] = "edge"
    azure_speech_key: SecretStr | None = None
    azure_speech_region: str | None = None
    default_voice: Literal["female", "male"] = "female"
    # Start a duplicate TTS request if a clause has produced no audio by then.
    tts_hedge_after_s: float | None = 0.5

    # --- Email ---
    email_provider: Literal["gmail_api", "smtp"] = "gmail_api"
    gmail_client_id: str | None = None
    gmail_client_secret: SecretStr | None = None
    gmail_refresh_token: SecretStr | None = None
    gmail_sender: str | None = None
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    email_allowed_domains: CsvStr = Field(
        default_factory=list,
        description="Recipient domains or exact addresses; empty list = any valid address.",
    )

    # --- Telegram ---
    telegram_bot_token: SecretStr | None = None
    telegram_allowed_chat_ids: CsvInt = Field(default_factory=list)
    telegram_escalation_chat_id: int | None = None
    # Chat that customer-facing messages go to in the demo (must be allow-listed).
    telegram_customer_chat_id: int | None = None

    # --- Limits ---
    max_audio_seconds: float = 30.0
    max_text_chars: int = 2000
    # Public website mode: hides operator-only data (escalation tickets) from visitors.
    public_deployment: bool = False
    rate_limit_turns_per_minute: int = 30
    rate_limit_outbound_per_hour: int = 20

    # --- Storage ---
    database_path: str = "data/sira.sqlite3"

    # --- Web UI ---
    # Built React app served at "/" (relative to backend/ by default).
    frontend_dist: str = str(Path(__file__).resolve().parents[3] / "frontend" / "dist")

    @field_validator("cors_origins", "email_allowed_domains", "groq_fallback_models", mode="before")
    @classmethod
    def _split_csv(cls, value: object) -> object:
        if isinstance(value, str):
            if value.strip().startswith("["):
                return json.loads(value)  # JSON list form is accepted too
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("telegram_allowed_chat_ids", mode="before")
    @classmethod
    def _split_ids(cls, value: object) -> object:
        if isinstance(value, str):
            if value.strip().startswith("["):
                return json.loads(value)
            return [int(item) for item in value.split(",") if item.strip()]
        if isinstance(value, int):
            return [value]
        return value

    def configured_services(self) -> dict[str, bool]:
        """Report which external services have credentials, without revealing them."""
        return {
            "llm": (
                self.groq_api_key is not None
                if self.llm_provider == "groq"
                else self.anthropic_api_key is not None
            ),
            "stt": {
                "groq": self.groq_api_key is not None,
                "azure": self.azure_speech_key is not None and bool(self.azure_speech_region),
                "local": True,
            }[self.stt_provider],
            "tts": (
                self.azure_speech_key is not None and bool(self.azure_speech_region)
                if self.tts_provider == "azure"
                else True
            ),
            "email": (
                self.gmail_refresh_token is not None and self.gmail_sender is not None
                if self.email_provider == "gmail_api"
                else self.smtp_password is not None and self.smtp_username is not None
            ),
            "telegram": self.telegram_bot_token is not None
            and bool(self.telegram_allowed_chat_ids),
        }

    def integration_gaps(self) -> dict[str, list[str]]:
        """Names of the variables still missing for email and Telegram (never values)."""
        if self.email_provider == "gmail_api":
            needed = {
                "GMAIL_CLIENT_ID": self.gmail_client_id,
                "GMAIL_CLIENT_SECRET": self.gmail_client_secret,
                "GMAIL_REFRESH_TOKEN": self.gmail_refresh_token,
                "GMAIL_SENDER": self.gmail_sender,
            }
        else:
            needed = {"SMTP_USERNAME": self.smtp_username, "SMTP_PASSWORD": self.smtp_password}
        email = [name for name, value in needed.items() if value is None]
        if (
            email
            and self.email_provider == "gmail_api"
            and self.smtp_username
            and self.smtp_password
        ):
            email = ["EMAIL_PROVIDER=smtp (SMTP credentials are set, but Gmail API is selected)"]
        telegram = [
            name
            for name, ok in {
                "TELEGRAM_BOT_TOKEN": self.telegram_bot_token is not None,
                "TELEGRAM_ALLOWED_CHAT_IDS": bool(self.telegram_allowed_chat_ids),
            }.items()
            if not ok
        ]
        return {"email": email, "telegram": telegram}


@lru_cache
def get_settings() -> Settings:
    return Settings()
