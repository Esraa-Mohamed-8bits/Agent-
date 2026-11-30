"""Builds the outbound integrations from settings (only those with credentials)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.core.config import Settings
from app.integrations.actions import ActionExecutor
from app.integrations.email import GmailApiSender, SmtpSender
from app.integrations.orders import OrderCancellationHandler
from app.integrations.policy import OutboundPolicy
from app.integrations.telegram import EscalationHub, TelegramClient, TelegramSender


@dataclass
class Integrations:
    actions: ActionExecutor
    escalations: EscalationHub
    policy: OutboundPolicy
    telegram: TelegramClient | None = None
    closeables: list[Any] = field(default_factory=list)

    async def aclose(self) -> None:
        await self.escalations.drain()
        for item in self.closeables:
            await item.aclose()


def build_integrations(settings: Settings, store: Any) -> Integrations:
    policy = OutboundPolicy(settings)
    senders: dict[str, Any] = {"cancel_order": OrderCancellationHandler()}
    closeables: list[Any] = []

    if (
        settings.email_provider == "gmail_api"
        and settings.gmail_refresh_token
        and (settings.gmail_client_id and settings.gmail_client_secret and settings.gmail_sender)
    ):
        senders["email"] = GmailApiSender(
            client_id=settings.gmail_client_id,
            client_secret=settings.gmail_client_secret.get_secret_value(),
            refresh_token=settings.gmail_refresh_token.get_secret_value(),
            sender=settings.gmail_sender,
            policy=policy,
        )
    elif settings.email_provider == "smtp" and settings.smtp_username and settings.smtp_password:
        senders["email"] = SmtpSender(
            host=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_username,
            password=settings.smtp_password.get_secret_value(),
            sender=settings.gmail_sender or settings.smtp_username,
            policy=policy,
        )
    if "email" in senders:
        closeables.append(senders["email"])

    telegram = None
    if settings.telegram_bot_token is not None:
        telegram = TelegramClient(settings.telegram_bot_token.get_secret_value())
        closeables.append(telegram)
        if settings.telegram_allowed_chat_ids:
            senders["telegram"] = TelegramSender(telegram, policy)

    return Integrations(
        actions=ActionExecutor(senders, audit=store, policy=policy),
        escalations=EscalationHub(store, telegram, settings.telegram_escalation_chat_id),
        policy=policy,
        telegram=telegram,
        closeables=closeables,
    )
