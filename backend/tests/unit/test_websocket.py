"""WebSocket protocol tests (SIMULATED LLM + STT)."""

import asyncio
import math
import struct

from tests.fakes import ScriptedLLM, text_reply


def _pcm_tone(seconds=1.0, rate=16000):
    return b"".join(
        struct.pack("<h", int(8000 * math.sin(2 * math.pi * 220 * i / rate)))
        for i in range(int(seconds * rate))
    )


def _drain_turn(ws):
    events = []
    while True:
        event = ws.receive_json()
        events.append(event)
        if event["type"] == "state" and event["state"] == "idle" and len(events) > 1:
            return events


def test_ws_text_turn_streams_events_in_order(make_client):
    client = make_client(ScriptedLLM(text_reply("أهلًا! أقدر أساعدك في إيه النهارده؟")))
    conv = client.post("/api/v1/conversations").json()
    with client.websocket_connect(f"/ws/conversations/{conv['id']}") as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_json({"type": "user_text", "text": "السلام عليكم"})
        events = _drain_turn(ws)
    kinds = [e["type"] for e in events]
    assert kinds[0] == "state" and events[0]["state"] == "processing"
    assert kinds.index("text_delta") < kinds.index("clause") < kinds.index("final")
    assert kinds.index("final") < kinds.index("turn_complete")


def test_ws_binary_audio_turn(make_client):
    client = make_client(ScriptedLLM(text_reply("طلبك اتشحن.")))
    conv = client.post("/api/v1/conversations").json()
    with client.websocket_connect(f"/ws/conversations/{conv['id']}") as ws:
        ws.receive_json()
        ws.send_bytes(_pcm_tone())
        events = _drain_turn(ws)
    transcript = next(e for e in events if e["type"] == "transcript")
    assert "NV-10234" in transcript["text"]
    metrics = next(e for e in events if e["type"] == "turn_complete")["metrics"]
    assert metrics["stt_ms"] is not None


class SlowLLM:
    """SIMULATED LLM that streams slowly, so a barge-in can interrupt it."""

    def __init__(self):
        self.cancelled = False
        self.stopped = False  # ended early for any reason (cancelled, or sending failed)

    async def stream_turn(self, messages, tools, on_text):
        try:
            for _ in range(200):
                await on_text("كلام ")
                await asyncio.sleep(0.01)
        except asyncio.CancelledError:
            self.cancelled = True
            raise
        finally:
            self.stopped = True
        raise AssertionError("should have been interrupted")


def test_ws_interrupt_cancels_running_turn(make_client):
    llm = SlowLLM()
    client = make_client(llm)
    conv = client.post("/api/v1/conversations").json()
    with client.websocket_connect(f"/ws/conversations/{conv['id']}") as ws:
        ws.receive_json()
        ws.send_json({"type": "user_text", "text": "احكيلي حاجة طويلة"})
        while ws.receive_json()["type"] != "text_delta":
            pass
        ws.send_json({"type": "interrupt"})
        kinds = []
        while "interrupted" not in kinds:
            kinds.append(ws.receive_json()["type"])
    assert llm.cancelled is True


def test_ws_rejects_unknown_conversation(client):
    from starlette.websockets import WebSocketDisconnect

    try:
        with client.websocket_connect("/ws/conversations/conv_nope") as ws:
            ws.receive_json()
        raise AssertionError("expected close")
    except WebSocketDisconnect as exc:
        assert exc.code == 4404


def test_ws_bad_message_and_ping(client):
    conv = client.post("/api/v1/conversations").json()
    with client.websocket_connect(f"/ws/conversations/{conv['id']}") as ws:
        ws.receive_json()
        ws.send_text("{not json")
        assert ws.receive_json()["code"] == "bad_message"
        ws.send_json({"type": "ping"})
        assert ws.receive_json()["type"] == "pong"


def test_disconnect_mid_turn_cancels_cleanly(make_client):
    """Regression: closing the socket during a turn must not raise send-after-close."""
    import time

    llm = SlowLLM()
    client = make_client(llm)
    conv = client.post("/api/v1/conversations").json()
    with client.websocket_connect(f"/ws/conversations/{conv['id']}") as ws:
        ws.receive_json()
        ws.send_json({"type": "user_text", "text": "احكيلي حاجة طويلة"})
        while ws.receive_json()["type"] != "text_delta":
            pass
    # Two valid ways the turn stops, depending on scheduling (the CI flake): the
    # server sees the disconnect and cancels the turn, or the turn's next send hits
    # the closed socket first. Either way the turn must end long before its 2 s
    # script and the server must stay healthy.
    deadline = time.time() + 1
    while not llm.stopped and time.time() < deadline:
        time.sleep(0.02)
    assert llm.stopped
    assert client.get("/health").status_code == 200
