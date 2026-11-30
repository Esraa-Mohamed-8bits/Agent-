"""Operator endpoint tests (SIMULATED senders)."""

from tests.fakes import ScriptedLLM


class OkSender:
    def __init__(self):
        self.sent = []

    async def send(self, payload, profile):
        self.sent.append((payload, profile))
        return {"status": "sent", "message_id": "m1", "provider": "fake"}


def test_operator_send_disabled_without_api_key(client):
    response = client.post(
        "/api/v1/integrations/email/send", json={"to": "a@example.com", "subject": "s", "body": "b"}
    )
    assert response.status_code == 403
    assert client.get("/api/v1/integrations/status").json()["operator_endpoints_enabled"] is False


def test_operator_send_with_api_key(make_client):
    client = make_client(ScriptedLLM(), api_key="op-key")
    sender = OkSender()
    client.app.state.integrations.actions._senders["email"] = sender
    headers = {"X-API-Key": "op-key"}
    response = client.post(
        "/api/v1/integrations/email/send",
        headers=headers,
        json={"to": "a@example.com", "subject": "s", "body": "b"},
    )
    assert response.status_code == 200 and response.json()["status"] == "sent"
    assert sender.sent[0][0]["to"] == "a@example.com"


def test_operator_telegram_unconfigured_is_503(make_client):
    client = make_client(ScriptedLLM(), api_key="op-key")
    response = client.post(
        "/api/v1/integrations/telegram/send",
        headers={"X-API-Key": "op-key"},
        json={"message": "مرحبا"},
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_not_configured"


def test_escalations_listing(make_client):
    from tests.fakes import text_reply, tool_call

    llm = ScriptedLLM(
        tool_call("escalate_to_human", {"reason": "r", "summary": "s", "priority": "high"}),
        text_reply("حولتك لموظف."),
    )
    client = make_client(llm)
    conv = client.post("/api/v1/conversations").json()
    client.post(f"/api/v1/conversations/{conv['id']}/messages", json={"text": "عايز موظف"})
    tickets = client.get("/api/v1/escalations").json()
    assert len(tickets) == 1 and tickets[0]["conversation_id"] == conv["id"]
