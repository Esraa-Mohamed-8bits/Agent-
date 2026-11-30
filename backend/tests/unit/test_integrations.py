"""Email / Telegram integration tests against MOCKED transports (no network, no real sends)."""

import base64
import email
import json
from email import policy as email_policy

import httpx
import pytest

from app.core.config import Settings
from app.core.errors import (
    ActionNotAuthorizedError,
    ExternalServiceError,
    RateLimitedError,
    ServiceNotConfiguredError,
)
from app.integrations.actions import ActionExecutor
from app.integrations.email import GmailApiSender, SmtpSender
from app.integrations.policy import OutboundPolicy
from app.integrations.telegram import (
    EscalationHub,
    TelegramClient,
    TelegramSender,
    format_escalation_alert,
)

EMAIL = {
    "to": "Mona@Example.com",
    "subject": "تأكيد طلبك",
    "body": "طلبك NV-10234 اتشحن.",
    "kind": "confirmation",
}


def _policy(**overrides):
    base = {
        "telegram_allowed_chat_ids": [111, 222],
        "telegram_customer_chat_id": 111,
        "rate_limit_outbound_per_hour": 20,
    }
    return OutboundPolicy(Settings(**{**base, **overrides}))


# ─── Policy ────────────────────────────────────────────────────────────────


def test_policy_normalises_email_and_adds_demo_footer():
    checked = _policy().check_email(EMAIL)
    assert checked["to"] == "Mona@example.com"
    assert checked["body"].startswith("طلبك NV-10234") and "شركة خيالية" in checked["body"]


def test_policy_rejects_bad_address_domain_and_card_numbers():
    with pytest.raises(ActionNotAuthorizedError):
        _policy().check_email({**EMAIL, "to": "not-an-email"})
    with pytest.raises(ActionNotAuthorizedError):
        _policy(email_allowed_domains=["neurova.example"]).check_email(EMAIL)
    with pytest.raises(ActionNotAuthorizedError):
        _policy().check_email({**EMAIL, "body": "كارتي 4111 1111 1111 1111"})


def test_policy_telegram_allow_list_and_escaping():
    policy = _policy()
    assert policy.telegram_target({}) == 111
    assert policy.telegram_target({"telegram_chat_id": 222}) == 222
    with pytest.raises(ActionNotAuthorizedError):
        policy.telegram_target({"telegram_chat_id": 999})
    assert "&lt;script&gt;" in policy.check_telegram_text("<script>x</script>")


def test_policy_without_allowed_chats_blocks_telegram():
    with pytest.raises(ActionNotAuthorizedError):
        OutboundPolicy(Settings(telegram_allowed_chat_ids=[])).telegram_target({})


def test_outbound_rate_limit_per_conversation():
    policy = _policy(rate_limit_outbound_per_hour=2)
    policy.check_rate("c1")
    policy.check_rate("c1")
    with pytest.raises(RateLimitedError):
        policy.check_rate("c1")
    policy.check_rate("c2")  # other conversations unaffected


# ─── Gmail API ─────────────────────────────────────────────────────────────


def _gmail(handler, policy=None):
    return GmailApiSender(
        client_id="cid",
        client_secret="sec",
        refresh_token="rt",
        sender="bot@example.com",
        policy=policy or _policy(),
        transport=httpx.MockTransport(handler),
    )


async def test_gmail_refreshes_token_once_and_sends_arabic_mime():
    calls = {"token": 0, "send": []}

    def handler(request: httpx.Request):
        if request.url.host == "oauth2.googleapis.com":
            calls["token"] += 1
            assert b"grant_type=refresh_token" in request.content
            return httpx.Response(200, json={"access_token": "at-1", "expires_in": 3600})
        assert request.headers["authorization"] == "Bearer at-1"
        calls["send"].append(json.loads(request.content)["raw"])
        return httpx.Response(200, json={"id": "msg-1"})

    sender = _gmail(handler)
    first = await sender.send(EMAIL, {})
    await sender.send(EMAIL, {})
    assert first == {"status": "sent", "message_id": "msg-1", "provider": "gmail_api"}
    assert calls["token"] == 1  # access token cached
    message = email.message_from_bytes(
        base64.urlsafe_b64decode(calls["send"][0]), policy=email_policy.default
    )
    assert message["To"] == "Mona@example.com" and message["Subject"] == "تأكيد طلبك"
    plain = message.get_body(("plain",)).get_content()
    html_part = message.get_body(("html",)).get_content()
    assert "NV-10234" in plain and 'dir="rtl"' in html_part
    await sender.aclose()


async def test_gmail_retries_once_after_401():
    tokens = iter(["old", "new"])
    seen = []

    def handler(request):
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": next(tokens), "expires_in": 3600})
        seen.append(request.headers["authorization"])
        return httpx.Response(401 if len(seen) == 1 else 200, json={"id": "m"})

    assert (await _gmail(handler).send(EMAIL, {}))["status"] == "sent"
    assert seen == ["Bearer old", "Bearer new"]


async def test_gmail_bad_refresh_token_is_not_configured():
    with pytest.raises(ServiceNotConfiguredError):
        await _gmail(lambda r: httpx.Response(400, json={"error": "invalid_grant"})).send(EMAIL, {})


async def test_gmail_policy_runs_before_any_network_call():
    def handler(request):
        raise AssertionError("must not be called")

    with pytest.raises(ActionNotAuthorizedError):
        await _gmail(handler).send({**EMAIL, "to": "bad"}, {})


# ─── SMTP ──────────────────────────────────────────────────────────────────


class FakeSMTP:
    instances = []

    def __init__(self, host, port, timeout):
        self.host, self.port, self.sent, self.tls = host, port, [], False
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self):
        self.tls = True

    def login(self, user, password):
        if password != "app-pass":
            import smtplib

            raise smtplib.SMTPAuthenticationError(535, b"bad")

    def send_message(self, message):
        self.sent.append(message)


async def test_smtp_sends_with_starttls(monkeypatch):
    monkeypatch.setattr("app.integrations.email.smtplib.SMTP", FakeSMTP)
    sender = SmtpSender(
        host="smtp.example.com",
        port=587,
        username="u",
        password="app-pass",
        sender="bot@example.com",
        policy=_policy(),
    )
    result = await sender.send(EMAIL, {})
    smtp = FakeSMTP.instances[-1]
    assert result["status"] == "sent" and smtp.tls and smtp.sent[0]["Subject"] == "تأكيد طلبك"


async def test_smtp_bad_login(monkeypatch):
    monkeypatch.setattr("app.integrations.email.smtplib.SMTP", FakeSMTP)
    sender = SmtpSender(
        host="h",
        port=587,
        username="u",
        password="wrong",
        sender="bot@example.com",
        policy=_policy(),
    )
    with pytest.raises(ServiceNotConfiguredError):
        await sender.send(EMAIL, {})


# ─── Telegram ──────────────────────────────────────────────────────────────


def _telegram(handler):
    return TelegramClient("123456:TESTTOKEN", transport=httpx.MockTransport(handler))


async def test_telegram_sender_posts_html_to_allow_listed_chat():
    sent = {}

    def handler(request):
        sent["path"] = request.url.path
        sent["body"] = json.loads(request.content)
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 42}})

    result = await TelegramSender(_telegram(handler), _policy()).send(
        {"message": "طلبك اتشحن <b>"}, {}
    )
    assert result == {"status": "sent", "message_id": "42", "provider": "telegram"}
    assert sent["path"] == "/bot123456:TESTTOKEN/sendMessage"
    assert sent["body"]["chat_id"] == 111 and sent["body"]["parse_mode"] == "HTML"
    assert "&lt;b&gt;" in sent["body"]["text"]


async def test_telegram_retries_short_429(monkeypatch):
    responses = iter(
        [
            httpx.Response(429, json={"ok": False, "parameters": {"retry_after": 0}}),
            httpx.Response(200, json={"ok": True, "result": {"message_id": 7}}),
        ]
    )
    assert await _telegram(lambda r: next(responses)).send_message(111, "x") == 7


@pytest.mark.parametrize(
    "status,error",
    [(401, ServiceNotConfiguredError), (400, ExternalServiceError), (403, ExternalServiceError)],
)
async def test_telegram_errors(status, error):
    client = _telegram(lambda r: httpx.Response(status, json={"ok": False, "description": "x"}))
    with pytest.raises(error):
        await client.send_message(111, "x")


# ─── Executor, audit and escalation alerts ─────────────────────────────────


class MemoryAudit:
    def __init__(self):
        self.rows = []
        self.tickets = []

    async def audit_action(self, conversation_id, action_id, kind, status, detail=None):
        self.rows.append((conversation_id, action_id, kind, status, detail))

    async def create_escalation(self, conversation_id, ticket):
        self.tickets.append(ticket)


async def test_executor_audits_success_block_and_rate_limit():
    class OkSender:
        async def send(self, payload, profile):
            return {"status": "sent", "message_id": "m1"}

    audit = MemoryAudit()
    executor = ActionExecutor(
        {"email": OkSender()}, audit=audit, policy=_policy(rate_limit_outbound_per_hour=1)
    )
    await executor.execute({"id": "a1", "kind": "email", "payload": EMAIL}, {}, "c1")
    with pytest.raises(RateLimitedError):
        await executor.execute({"id": "a2", "kind": "email", "payload": EMAIL}, {}, "c1")
    with pytest.raises(ServiceNotConfiguredError):
        await executor.execute({"id": "a3", "kind": "telegram", "payload": {}}, {}, "c1")
    assert [row[3] for row in audit.rows] == ["sent", "failed", "failed"]


async def test_escalation_hub_alerts_staff_in_background():
    sent = []

    def handler(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 1}})

    audit = MemoryAudit()
    hub = EscalationHub(audit, _telegram(handler), staff_chat_id=999)
    ticket = {
        "ticket_id": "ESC-1",
        "priority": "high",
        "reason": "خصم مرتين",
        "summary": "العميل <اتخصم> مرتين",
        "customer": {"name": "منى", "order_id": "NV-10234"},
    }
    await hub.create_escalation("conv_1", ticket)
    await hub.drain()
    assert audit.tickets == [ticket]
    assert sent[0]["chat_id"] == 999 and "ESC-1" in sent[0]["text"]
    assert "&lt;اتخصم&gt;" in sent[0]["text"]
    assert audit.rows[-1][2:4] == ("escalation_alert", "sent")


async def test_escalation_alert_failure_is_audited_not_raised():
    audit = MemoryAudit()
    hub = EscalationHub(audit, _telegram(lambda r: httpx.Response(500, json={})), 999)
    await hub.create_escalation("c", {"ticket_id": "ESC-2"})
    await hub.drain()
    assert audit.rows[-1][3] == "failed"


def test_escalation_alert_contains_no_contact_details():
    text = format_escalation_alert(
        "c",
        {
            "ticket_id": "E",
            "customer": {"name": "منى"},
            "summary": "s",
            "reason": "r",
            "priority": "low",
        },
    )
    assert "@" not in text
