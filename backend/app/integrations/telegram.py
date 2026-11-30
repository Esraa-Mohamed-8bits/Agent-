"""Telegram Bot API integration: customer notifications and staff escalation alerts."""

from __future__ import annotations

import asyncio
import html
import logging
from typing import Any

import httpx

from app.core.errors import ExternalServiceError, ServiceNotConfiguredError
from app.core.logging import log_event
from app.integrations.policy import OutboundPolicy

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org"
_MAX_RETRY_AFTER_S = 3.0


class TelegramClient:
    def __init__(self, token: str, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        # The token is part of the URL path; it is never logged (httpx logs are silenced
        # and our redaction filter masks bot-token-shaped strings).
        self._http = httpx.AsyncClient(
            base_url=f"{TELEGRAM_API}/bot{token}",
            timeout=httpx.Timeout(10.0, connect=5.0),
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def send_message(self, chat_id: int, html_text: str) -> int:
        payload = {
            "chat_id": chat_id,
            "text": html_text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        for attempt in range(2):
            try:
                response = await self._http.post("/sendMessage", json=payload)
            except httpx.HTTPError as exc:
                raise ExternalServiceError(
                    f"Telegram request failed: {type(exc).__name__}"
                ) from exc
            data = _json(response)
            if response.status_code == 429 and attempt == 0:
                retry_after = float(data.get("parameters", {}).get("retry_after", 99))
                if retry_after <= _MAX_RETRY_AFTER_S:
                    await asyncio.sleep(retry_after)
                    continue
            break
        if response.status_code == 401:
            raise ServiceNotConfiguredError("Telegram bot token rejected")
        if response.status_code in (400, 403):
            # e.g. "chat not found" or "bot was blocked by the user"
            raise ExternalServiceError(
                f"Telegram refused the message: {data.get('description', '')}"
            )
        if response.status_code >= 400 or not data.get("ok"):
            raise ExternalServiceError(f"Telegram error {response.status_code}")
        return int(data["result"]["message_id"])


def _json(response: httpx.Response) -> dict[str, Any]:
    try:
        return response.json()
    except ValueError:
        return {}


class TelegramSender:
    """Sends a customer-confirmed message to the customer's allow-listed chat."""

    def __init__(self, client: TelegramClient, policy: OutboundPolicy) -> None:
        self._client = client
        self._policy = policy

    async def send(self, payload: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
        chat_id = self._policy.telegram_target(profile)
        text = self._policy.check_telegram_text(str(payload.get("message", "")))
        message_id = await self._client.send_message(chat_id, text)
        log_event(logger, "telegram_sent", chat_id=chat_id, message_id=message_id)
        return {"status": "sent", "message_id": str(message_id), "provider": "telegram"}


def format_escalation_alert(conversation_id: str, ticket: dict[str, Any]) -> str:
    """Staff-facing alert. Customer PII is limited to name and order number."""
    priority = {"high": "🔴 عالية", "normal": "🟡 عادية", "low": "🟢 منخفضة"}.get(
        ticket.get("priority", ""), ticket.get("priority", "")
    )
    customer = ticket.get("customer", {})
    lines = [
        f"<b>تحويل لموظف – {html.escape(ticket.get('ticket_id', ''))}</b>",
        f"الأولوية: {priority}",
        f"السبب: {html.escape(ticket.get('reason', ''))}",
        f"الملخص: {html.escape(ticket.get('summary', ''))}",
    ]
    if customer.get("name"):
        lines.append(f"العميل: {html.escape(str(customer['name']))}")
    if customer.get("order_id"):
        lines.append(f"رقم الطلب: {html.escape(str(customer['order_id']))}")
    lines.append(f"المحادثة: <code>{html.escape(conversation_id)}</code>")
    return "\n".join(lines)


class EscalationHub:
    """Stores escalation tickets and alerts staff on Telegram without delaying the voice reply."""

    def __init__(
        self, store: Any, client: TelegramClient | None, staff_chat_id: int | None
    ) -> None:
        self._store = store
        self._client = client
        self._staff_chat_id = staff_chat_id
        self._tasks: set[asyncio.Task[None]] = set()

    async def create_escalation(self, conversation_id: str, ticket: dict[str, Any]) -> None:
        await self._store.create_escalation(conversation_id, ticket)
        if self._client is not None and self._staff_chat_id is not None:
            task = asyncio.create_task(self._alert(conversation_id, ticket))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

    async def _alert(self, conversation_id: str, ticket: dict[str, Any]) -> None:
        assert self._client is not None and self._staff_chat_id is not None
        status, detail = "sent", None
        try:
            await self._client.send_message(
                self._staff_chat_id, format_escalation_alert(conversation_id, ticket)
            )
        except (ExternalServiceError, ServiceNotConfiguredError) as exc:
            status, detail = "failed", exc.detail
        log_event(
            logger,
            "escalation_alert",
            logging.INFO if status == "sent" else logging.WARNING,
            ticket_id=ticket.get("ticket_id"),
            status=status,
            detail=detail,
        )
        await self._store.audit_action(
            conversation_id, ticket.get("ticket_id"), "escalation_alert", status, detail
        )

    async def drain(self) -> None:
        """Wait for pending alerts (used at shutdown and in tests)."""
        if self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)
