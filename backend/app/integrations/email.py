"""Email senders: Gmail API (OAuth2 refresh token, HTTPS) and SMTP (STARTTLS).

Both build the same UTF-8 MIME message (plain text + right-to-left HTML).
Policy checks (recipient validation, allow-list, content) run before either
sender is reached; see `OutboundPolicy`.
"""

from __future__ import annotations

import asyncio
import base64
import html
import logging
import smtplib
import time
from email.message import EmailMessage
from email.utils import make_msgid
from typing import Any

import httpx

from app.core.errors import ExternalServiceError, ServiceNotConfiguredError
from app.core.logging import log_event
from app.integrations.policy import OutboundPolicy

logger = logging.getLogger(__name__)

TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"


def build_message(sender: str, to: str, subject: str, body: str) -> EmailMessage:
    message = EmailMessage()
    message["From"] = f"Neurova AI <{sender}>"
    message["To"] = to
    message["Subject"] = subject
    message["Message-ID"] = make_msgid(domain=sender.rsplit("@", 1)[-1])
    message.set_content(body, charset="utf-8")
    paragraphs = "".join(
        f"<p>{html.escape(p).replace(chr(10), '<br>')}</p>" for p in body.split("\n\n") if p.strip()
    )
    message.add_alternative(
        f'<html><body dir="rtl" style="font-family:Tahoma,Arial,sans-serif;font-size:15px">'
        f"{paragraphs}</body></html>",
        subtype="html",
        charset="utf-8",
    )
    return message


class GmailApiSender:
    """Sends via the Gmail REST API with an OAuth2 refresh token (scope gmail.send)."""

    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str,
        refresh_token: str,
        sender: str,
        policy: OutboundPolicy,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._refresh_token = refresh_token
        self._sender = sender
        self._policy = policy
        self._http = httpx.AsyncClient(
            timeout=httpx.Timeout(15.0, connect=5.0), transport=transport
        )
        self._access_token: str | None = None
        self._expires_at = 0.0
        self._token_lock = asyncio.Lock()

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _token(self) -> str:
        async with self._token_lock:
            if self._access_token and time.monotonic() < self._expires_at - 60:
                return self._access_token
            try:
                response = await self._http.post(
                    TOKEN_URL,
                    data={
                        "grant_type": "refresh_token",
                        "client_id": self._client_id,
                        "client_secret": self._client_secret,
                        "refresh_token": self._refresh_token,
                    },
                )
            except httpx.HTTPError as exc:
                raise ExternalServiceError(
                    f"Google token request failed: {type(exc).__name__}"
                ) from exc
            if response.status_code in (400, 401):
                raise ServiceNotConfiguredError("Gmail OAuth refresh token rejected")
            if response.status_code >= 400:
                raise ExternalServiceError(f"Google token error {response.status_code}")
            data = response.json()
            self._access_token = data["access_token"]
            self._expires_at = time.monotonic() + float(data.get("expires_in", 3600))
            return self._access_token

    async def send(self, payload: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
        checked = self._policy.check_email(payload)
        message = build_message(self._sender, checked["to"], checked["subject"], checked["body"])
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
        for attempt in range(2):
            token = await self._token()
            try:
                response = await self._http.post(
                    GMAIL_SEND_URL, json={"raw": raw}, headers={"Authorization": f"Bearer {token}"}
                )
            except httpx.HTTPError as exc:
                raise ExternalServiceError(f"Gmail send failed: {type(exc).__name__}") from exc
            if response.status_code == 401 and attempt == 0:
                self._access_token = None  # token revoked or expired early: refresh once
                continue
            break
        if response.status_code >= 400:
            raise ExternalServiceError(f"Gmail send error {response.status_code}")
        message_id = response.json().get("id")
        log_event(
            logger, "email_sent", provider="gmail_api", to=checked["to"], message_id=message_id
        )
        return {"status": "sent", "message_id": message_id, "provider": "gmail_api"}


class SmtpSender:
    """SMTP with STARTTLS (e.g. Gmail + app password). Runs in a worker thread."""

    def __init__(
        self,
        *,
        host: str,
        port: int,
        username: str,
        password: str,
        sender: str,
        policy: OutboundPolicy,
        timeout_s: float = 15.0,
    ) -> None:
        self._host, self._port = host, port
        self._username, self._password = username, password
        self._sender = sender
        self._policy = policy
        self._timeout = timeout_s

    async def aclose(self) -> None:
        return None

    def _send_sync(self, message: EmailMessage) -> None:
        with smtplib.SMTP(self._host, self._port, timeout=self._timeout) as smtp:
            smtp.starttls()
            smtp.login(self._username, self._password)
            smtp.send_message(message)

    async def send(self, payload: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
        checked = self._policy.check_email(payload)
        message = build_message(self._sender, checked["to"], checked["subject"], checked["body"])
        try:
            await asyncio.to_thread(self._send_sync, message)
        except smtplib.SMTPAuthenticationError as exc:
            raise ServiceNotConfiguredError("SMTP login rejected") from exc
        except (smtplib.SMTPException, OSError) as exc:
            raise ExternalServiceError(f"SMTP send failed: {type(exc).__name__}") from exc
        log_event(logger, "email_sent", provider="smtp", to=checked["to"])
        return {"status": "sent", "message_id": message["Message-ID"], "provider": "smtp"}
