"""FastAPI endpoint tests (SIMULATED LLM + STT; real app, real SQLite store)."""

import io
import math
import struct
import wave

from tests.fakes import RecordingActions, ScriptedLLM, text_reply, tool_call


def _tone_wav(seconds=1.0, rate=16000, amplitude=8000):
    frames = b"".join(
        struct.pack("<h", int(amplitude * math.sin(2 * math.pi * 220 * i / rate)))
        for i in range(int(seconds * rate))
    )
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(frames)
    return buf.getvalue()


def _silent_wav(seconds=1.0, rate=16000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(seconds * rate))
    return buf.getvalue()


def test_create_and_list_conversations(client):
    created = client.post("/api/v1/conversations", json={"voice": "male"})
    assert created.status_code == 201
    conv = created.json()
    assert conv["voice"] == "male" and conv["id"].startswith("conv_")
    listed = client.get("/api/v1/conversations").json()
    assert [c["id"] for c in listed] == [conv["id"]]


def test_default_voice_and_voice_change(client):
    conv = client.post("/api/v1/conversations").json()
    assert conv["voice"] == "female"
    changed = client.put(f"/api/v1/conversations/{conv['id']}/voice", json={"voice": "male"})
    assert changed.json()["voice"] == "male"
    bad = client.put(f"/api/v1/conversations/{conv['id']}/voice", json={"voice": "robot"})
    assert bad.status_code == 422


def test_text_turn_returns_reply_clauses_and_metrics(make_client):
    client = make_client(ScriptedLLM(text_reply("أهلًا بيك! الشحن للقاهرة من يوم لـ 2 يوم عمل.")))
    conv = client.post("/api/v1/conversations").json()
    response = client.post(
        f"/api/v1/conversations/{conv['id']}/messages", json={"text": "الشحن بياخد قد إيه؟"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["reply"].startswith("أهلًا بيك")
    assert len(body["clauses"]) >= 2  # first clause released early
    assert body["intent"] == "shipping" and body["dialect"] == "egyptian"
    assert body["metrics"]["llm_first_token_ms"] is not None

    history = client.get(f"/api/v1/conversations/{conv['id']}").json()
    assert [m["role"] for m in history["messages"]] == ["user", "assistant"]
    assert client.get("/metrics").json()["stages"]["llm_first_token_ms"]["count"] == 1


def test_audio_turn_uses_stt_transcript(make_client):
    llm = ScriptedLLM(
        tool_call("lookup_order", {"order_id": "NV-10234"}), text_reply("طلبك اتشحن.")
    )
    client = make_client(llm)
    conv = client.post("/api/v1/conversations").json()
    response = client.post(
        f"/api/v1/conversations/{conv['id']}/audio",
        files={"audio": ("u.wav", _tone_wav(), "audio/wav")},
    )
    body = response.json()
    assert body["transcript"] == "عايز أعرف الأوردر NV-10234 فين"
    assert body["reply"] == "طلبك اتشحن."
    assert body["customer_profile"]["order_id"] == "NV-10234"
    assert body["metrics"]["stt_ms"] is not None


def test_silent_audio_skips_stt_and_llm(make_client):
    from tests.conftest import FakeSTT

    stt, llm = FakeSTT(), ScriptedLLM()
    client = make_client(llm, stt=stt)
    conv = client.post("/api/v1/conversations").json()
    body = client.post(
        f"/api/v1/conversations/{conv['id']}/audio",
        files={"audio": ("s.wav", _silent_wav(), "audio/wav")},
    ).json()
    assert body["no_speech"] is True
    assert stt.calls == 0 and llm.requests == []


def test_invalid_audio_rejected(client):
    conv = client.post("/api/v1/conversations").json()
    response = client.post(
        f"/api/v1/conversations/{conv['id']}/audio",
        files={"audio": ("x.wav", b"not a wav", "audio/wav")},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_audio"


def test_unknown_conversation_404(client):
    response = client.post("/api/v1/conversations/conv_missing/messages", json={"text": "مرحبا"})
    assert response.status_code == 404
    assert response.json()["error"]["message_ar"]


def test_confirm_endpoint_requires_pending_action(client):
    conv = client.post("/api/v1/conversations").json()
    response = client.post(
        f"/api/v1/conversations/{conv['id']}/actions/confirm", json={"decision": "yes"}
    )
    assert response.status_code == 404


def test_confirm_endpoint_executes_action(make_client):
    actions = RecordingActions()
    llm = ScriptedLLM(
        tool_call(
            "propose_email",
            {"to": "a@example.com", "subject": "ملخص", "body": "ملخص المكالمة", "kind": "summary"},
        ),
        text_reply("أبعت الملخص على a@example.com؟"),
    )
    client = make_client(llm, actions=actions)
    conv = client.post("/api/v1/conversations").json()
    first = client.post(
        f"/api/v1/conversations/{conv['id']}/messages",
        json={"text": "ابعتلي ملخص المكالمة على الإيميل"},
    ).json()
    assert first["pending_action"]["kind"] == "email" and actions.executed == []
    second = client.post(
        f"/api/v1/conversations/{conv['id']}/actions/confirm", json={"decision": "yes"}
    ).json()
    assert len(actions.executed) == 1 and second["pending_action"] is None


def test_unconfigured_email_integration_reports_failure_honestly(make_client):
    llm = ScriptedLLM(
        tool_call(
            "propose_email", {"to": "a@example.com", "subject": "s", "body": "b", "kind": "other"}
        ),
        text_reply("أبعته؟"),
    )
    client = make_client(llm)  # real ActionExecutor, no senders
    conv = client.post("/api/v1/conversations").json()
    client.post(f"/api/v1/conversations/{conv['id']}/messages", json={"text": "ابعت إيميل"})
    body = client.post(f"/api/v1/conversations/{conv['id']}/messages", json={"text": "أيوه"}).json()
    assert "ماقدرتش" in body["reply"]  # never claims it was sent


def test_api_key_enforced_when_configured(make_client):
    client = make_client(ScriptedLLM(), api_key="s3cret-key")
    assert client.post("/api/v1/conversations").status_code == 401
    ok = client.post("/api/v1/conversations", headers={"X-API-Key": "s3cret-key"})
    assert ok.status_code == 201
    assert client.get("/health").status_code == 200  # health stays public


def test_rate_limit(make_client):
    replies = [text_reply("تمام.") for _ in range(5)]
    client = make_client(ScriptedLLM(*replies), rate_limit_turns_per_minute=2)
    conv = client.post("/api/v1/conversations").json()
    codes = [
        client.post(
            f"/api/v1/conversations/{conv['id']}/messages", json={"text": "مرحبا"}
        ).status_code
        for _ in range(3)
    ]
    assert codes == [200, 200, 429]
