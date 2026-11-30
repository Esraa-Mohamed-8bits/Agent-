from __future__ import annotations

from fastapi import Request

from app.core.security import client_key
from app.services.conversation_service import ConversationService


def get_service(request: Request) -> ConversationService:
    return request.app.state.service


async def rate_limit_turns(request: Request) -> None:
    request.app.state.turn_limiter.check(client_key(request))
