from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class EmailSendRequest(BaseModel):
    to: str = Field(max_length=254)
    subject: str = Field(min_length=1, max_length=150)
    body: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None


class TelegramSendRequest(BaseModel):
    message: str = Field(min_length=1, max_length=3500)
    chat_id: int | None = Field(
        default=None, description="Allow-listed chat; defaults to TELEGRAM_CUSTOMER_CHAT_ID"
    )
    conversation_id: str | None = None


class SendResult(BaseModel):
    status: str
    provider: str | None = None
    message_id: str | None = None


class IntegrationStatus(BaseModel):
    email: bool
    telegram: bool
    escalation_alerts: bool
    operator_endpoints_enabled: bool
    # Variable NAMES still missing in .env (values are never returned).
    missing: dict[str, list[str]] = {}


class EscalationOut(BaseModel):
    ticket_id: str
    conversation_id: str
    created_at: str
    reason: str
    summary: str
    priority: str
    customer: dict[str, Any] = Field(default_factory=dict)
