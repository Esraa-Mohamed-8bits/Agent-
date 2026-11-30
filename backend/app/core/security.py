"""API-key authentication and a small in-memory rate limiter."""

from __future__ import annotations

import hmac
import time
from collections import defaultdict, deque

from fastapi import Header, Request, WebSocket

from app.core.config import get_settings
from app.core.errors import NeurovaError, RateLimitedError


class UnauthorizedError(NeurovaError):
    status_code = 401
    code = "unauthorized"
    message_ar = "غير مصرح."


def check_api_key(provided: str | None) -> None:
    expected = get_settings().api_key
    if expected is None:
        return  # auth disabled (local development)
    if not provided or not hmac.compare_digest(provided, expected.get_secret_value()):
        raise UnauthorizedError("missing or invalid API key")


async def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    check_api_key(x_api_key)


def websocket_api_key(websocket: WebSocket) -> str | None:
    return websocket.query_params.get("api_key") or websocket.headers.get("x-api-key")


class SlidingWindowLimiter:
    """Per-key sliding-window limiter. Single-process; good enough for one replica."""

    def __init__(self, limit: int, window_s: float) -> None:
        self.limit = limit
        self.window_s = window_s
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        hits = self._hits[key]
        while hits and now - hits[0] > self.window_s:
            hits.popleft()
        if len(hits) >= self.limit:
            raise RateLimitedError(f"rate limit exceeded for {key}")
        hits.append(now)


def client_key(request: Request | WebSocket) -> str:
    return request.client.host if request.client else "unknown"
