"""Operator endpoints for email / Telegram.

Customer-initiated messages go through the agent's propose → confirm flow
(`/conversations/{id}/actions/confirm`). These endpoints let a trusted operator
(e.g. support staff, the demo presenter) send directly. They are disabled
unless an API key is configured, so they can never be reached anonymously.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Request

from app.core.config import get_settings
from app.core.errors import ActionNotAuthorizedError
from app.core.security import require_api_key
from app.schemas.integrations import (
    EmailSendRequest,
    EscalationOut,
    IntegrationStatus,
    SendResult,
    TelegramSendRequest,
)

router = APIRouter(prefix="/api/v1", tags=["integrations"], dependencies=[Depends(require_api_key)])


def require_operator_mode() -> None:
    if get_settings().api_key is None:
        raise ActionNotAuthorizedError(
            "operator send endpoints are disabled until API_KEY is configured"
        )


def _action(kind: str, payload: dict[str, Any]) -> dict[str, Any]:
    return {"id": f"op_{uuid.uuid4().hex[:12]}", "kind": kind, "payload": payload}


@router.get("/integrations/status", response_model=IntegrationStatus)
async def integration_status(request: Request) -> IntegrationStatus:
    integrations = request.app.state.integrations
    configured = integrations.actions.configured
    settings = get_settings()
    return IntegrationStatus(
        email=configured["email"],
        telegram=configured["telegram"],
        escalation_alerts=integrations.telegram is not None
        and settings.telegram_escalation_chat_id is not None,
        operator_endpoints_enabled=settings.api_key is not None,
        missing=settings.integration_gaps(),
    )


@router.post(
    "/integrations/email/send",
    response_model=SendResult,
    dependencies=[Depends(require_operator_mode)],
    summary="Operator: send an email",
)
async def send_email(body: EmailSendRequest, request: Request) -> dict[str, Any]:
    action = _action("email", body.model_dump(exclude={"conversation_id"}))
    return await request.app.state.integrations.actions.execute(action, {}, body.conversation_id)


@router.post(
    "/integrations/telegram/send",
    response_model=SendResult,
    dependencies=[Depends(require_operator_mode)],
    summary="Operator: send a Telegram message to an allow-listed chat",
)
async def send_telegram(body: TelegramSendRequest, request: Request) -> dict[str, Any]:
    profile = {"telegram_chat_id": body.chat_id} if body.chat_id is not None else {}
    action = _action("telegram", {"message": body.message})
    return await request.app.state.integrations.actions.execute(
        action, profile, body.conversation_id
    )


@router.get(
    "/escalations",
    response_model=list[EscalationOut],
    summary="Tickets handed to human representatives",
)
async def list_escalations(request: Request) -> list[dict[str, Any]]:
    if get_settings().public_deployment:
        # Tickets hold customers' details; on a public site staff read them on Telegram.
        raise ActionNotAuthorizedError("escalation tickets are not listed on a public deployment")
    return await request.app.state.service.store.list_escalations()
