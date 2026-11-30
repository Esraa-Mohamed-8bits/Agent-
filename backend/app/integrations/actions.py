"""Executes customer-confirmed outbound actions (email / Telegram).

The concrete senders (Gmail API / SMTP, Telegram Bot API) are plugged in as
`senders`. Until a sender is configured, the action fails with a typed
`ServiceNotConfiguredError`; the agent speaks a polite apology. It never
pretends the message was sent. Every attempt is written to the audit table.
"""

from __future__ import annotations

import logging
from typing import Any, Protocol

from app.core.errors import ActionNotAuthorizedError, NeurovaError, ServiceNotConfiguredError
from app.core.logging import log_event

logger = logging.getLogger(__name__)


class Sender(Protocol):
    async def send(self, payload: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]: ...


class AuditSink(Protocol):
    async def audit_action(
        self,
        conversation_id: str | None,
        action_id: str | None,
        kind: str,
        status: str,
        detail: str | None = None,
    ) -> None: ...


class ActionExecutor:
    def __init__(self, senders: dict[str, Sender], audit: AuditSink | None = None) -> None:
        self._senders = senders
        self._audit = audit

    async def execute(
        self, action: dict[str, Any], profile: dict[str, Any], conversation_id: str | None = None
    ) -> dict[str, Any]:
        kind = action.get("kind", "unknown")
        sender = self._senders.get(kind)
        try:
            if sender is None:
                raise ServiceNotConfiguredError(f"{kind} integration is not configured")
            result = await sender.send(action.get("payload", {}), profile)
            status = result.get("status", "sent")
            detail = result.get("message_id")
        except ActionNotAuthorizedError as exc:
            status, detail = "blocked", exc.detail
            await self._record(conversation_id, action, status, detail)
            raise
        except NeurovaError as exc:
            status, detail = "failed", exc.code
            await self._record(conversation_id, action, status, detail)
            raise
        await self._record(conversation_id, action, status, detail)
        return result

    async def _record(
        self, conversation_id: str | None, action: dict[str, Any], status: str, detail: str | None
    ) -> None:
        log_event(
            logger,
            "action_executed",
            logging.INFO if status == "sent" else logging.WARNING,
            kind=action.get("kind"),
            action_id=action.get("id"),
            status=status,
            detail=detail,
        )
        if self._audit is not None:
            await self._audit.audit_action(
                conversation_id, action.get("id"), action.get("kind", "unknown"), status, detail
            )
