"""Server-side safeguards applied to every outbound message, whatever asked for it.

The agent can only *propose* a message, and the customer must confirm it.
This module is the last line of defence before anything leaves the server:
recipient validation, allow-lists, content limits and outbound rate limits.
"""

from __future__ import annotations

import html
import re
from typing import Any

from app.agents.tools import validate_email_address
from app.core.config import Settings
from app.core.errors import ActionNotAuthorizedError, RateLimitedError
from app.core.logging import redact_secrets
from app.core.security import SlidingWindowLimiter

DEMO_FOOTER_AR = (
    "\n\n—\nأُرسلت هذه الرسالة بواسطة المساعد الصوتي سيرا (مشروع تجريبي – شركة سيرا "
    "للإلكترونيات شركة خيالية)."
)
_CARD_NUMBER_RE = re.compile(r"\b(?:\d[ -]?){13,19}\b")
TELEGRAM_MAX_CHARS = 4096


class OutboundPolicy:
    def __init__(self, settings: Settings) -> None:
        self._allowed_domains = {d.lower() for d in settings.email_allowed_domains}
        self._allowed_chats = set(settings.telegram_allowed_chat_ids)
        self._default_chat = (
            settings.telegram_customer_chat_id
            if settings.telegram_customer_chat_id is not None
            else (
                settings.telegram_allowed_chat_ids[0]
                if settings.telegram_allowed_chat_ids
                else None
            )
        )
        hourly = settings.rate_limit_outbound_per_hour
        self._per_conversation = SlidingWindowLimiter(hourly, 3600.0)
        self._global = SlidingWindowLimiter(hourly * 10, 3600.0)

    # ─── Rate limits ─────────────────────────────────────────────────────

    def check_rate(self, conversation_id: str | None) -> None:
        try:
            self._global.check("global")
            self._per_conversation.check(conversation_id or "operator")
        except RateLimitedError as exc:
            raise RateLimitedError(
                "outbound message limit reached",
                message_ar="وصلنا للحد المسموح من الرسايل دلوقتي، جرب بعد شوية.",
            ) from exc

    # ─── Content ─────────────────────────────────────────────────────────

    @staticmethod
    def check_content(text: str) -> str:
        if _CARD_NUMBER_RE.search(text):
            raise ActionNotAuthorizedError(
                "message appears to contain a payment card number",
                message_ar="الرسالة فيها بيانات حساسة، فمش هقدر أبعتها.",
            )
        return redact_secrets(text)

    # ─── Email ───────────────────────────────────────────────────────────

    def check_email(self, payload: dict[str, Any]) -> dict[str, str]:
        try:
            to = validate_email_address(str(payload.get("to", "")))
        except ValueError as exc:
            raise ActionNotAuthorizedError(
                "invalid recipient address", message_ar="عنوان الإيميل مش صحيح."
            ) from exc
        domain = to.rsplit("@", 1)[1].lower()
        # Entries may be domains ("example.com") or exact addresses ("me@gmail.com").
        if self._allowed_domains and not ({domain, to.lower()} & self._allowed_domains):
            raise ActionNotAuthorizedError(
                f"recipient domain {domain} is not allow-listed",
                message_ar="مش مسموح أبعت إيميل للعنوان ده.",
            )
        subject = " ".join(str(payload.get("subject", "")).split())[:150]
        body = str(payload.get("body", ""))[:4000]
        if not subject or not body.strip():
            raise ActionNotAuthorizedError("empty subject or body")
        return {
            "to": to,
            "subject": self.check_content(subject),
            "body": self.check_content(body) + DEMO_FOOTER_AR,
        }

    # ─── Telegram ────────────────────────────────────────────────────────

    def telegram_target(self, profile: dict[str, Any]) -> int:
        """Pick the chat for a customer message; it must be on the allow-list."""
        requested = profile.get("telegram_chat_id", self._default_chat)
        try:
            chat_id = int(requested) if requested is not None else None
        except (TypeError, ValueError):
            chat_id = None
        if chat_id is None or chat_id not in self._allowed_chats:
            raise ActionNotAuthorizedError(
                "no allow-listed Telegram chat for this customer",
                message_ar="مفيش حساب تليجرام مربوط ومسموح بيه للعميل ده.",
            )
        return chat_id

    def check_telegram_text(self, text: str) -> str:
        text = self.check_content(text.strip())
        if not text:
            raise ActionNotAuthorizedError("empty Telegram message")
        footer = "\n\n<i>سيرا – مساعد تجريبي (سيرا شركة خيالية)</i>"
        escaped = html.escape(text)[: TELEGRAM_MAX_CHARS - len(footer)]
        return escaped + footer
