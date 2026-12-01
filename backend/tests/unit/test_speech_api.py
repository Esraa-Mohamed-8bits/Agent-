"""Speech output through the real app (SIMULATED LLM and TTS)."""

import base64
import io
import wave

from tests.fakes import RecordingTTS, ScriptedLLM, text_reply

REPLY = "أهلًا بيك! الشحن للقاهرة من يوم لـ 2 يوم عمل."


def test_ws_streams_binary_audio_per_clause_in_order(make_client):
    tts = RecordingTTS()
    client = make_client(ScriptedLLM(text_reply(REPLY)), tts=tts)
    conv = client.post("/api/v1/conversations", json={"voice": "male"}).json()
    sequence = []
    with client.websocket_connect(f"/ws/conversations/{conv['id']}") as ws:
        ws.receive_json()
        ws.send_json({"type": "user_text", "text": "الشحن بياخد قد إيه؟"})
        while True:
            message = ws.receive()
            if message.get("bytes") is not None:
                sequence.append(("bytes", len(message["bytes"])))
                continue
            import json

            event = json.loads(message["text"])
            sequence.append((event["type"], event.get("index")))
            if event["type"] == "audio_start":
                assert event["sample_rate"] == 24000 and event["format"] == "pcm_s16le"
            if event["type"] == "turn_complete":
                metrics = event["metrics"]
                assert event["voice"] == "male"
            if event["type"] == "state" and event.get("state") == "idle":
                break
    starts = [i for kind, i in sequence if kind == "audio_start"]
    assert starts == [0, 1]
    first_start = sequence.index(("audio_start", 0))
    assert sequence[first_start + 1][0] == "bytes"
    assert [voice for _, voice in tts.calls] == ["male", "male"]
    assert (
        metrics["tts_first_audio_ms"] is not None
        and metrics["server_to_first_audio_ms"] is not None
    )


def test_rest_turn_returns_wav_when_requested(make_client):
    client = make_client(ScriptedLLM(text_reply(REPLY)), tts=RecordingTTS())
    conv = client.post("/api/v1/conversations").json()
    body = client.post(
        f"/api/v1/conversations/{conv['id']}/messages?include_audio=true", json={"text": "مرحبا"}
    ).json()
    with wave.open(io.BytesIO(base64.b64decode(body["audio_wav_base64"]))) as wav:
        assert (
            wav.getframerate() == 24000 and wav.getnframes() >= 2 * 3 * 240
        )  # speech + natural pauses
    assert body["voice"] == "female"


def test_voice_persists_and_change_applies_to_next_turn(make_client):
    tts = RecordingTTS()
    client = make_client(
        ScriptedLLM(text_reply("أهلًا."), text_reply("تمام."), text_reply("ماشي.")), tts=tts
    )
    conv = client.post("/api/v1/conversations", json={"voice": "female"}).json()
    url = f"/api/v1/conversations/{conv['id']}/messages"
    client.post(url, json={"text": "أهلا"})
    client.post(url, json={"text": "تمام"})
    client.put(f"/api/v1/conversations/{conv['id']}/voice", json={"voice": "male"})
    client.post(url, json={"text": "ماشي"})
    assert [voice for _, voice in tts.calls] == ["female", "female", "male"]


def test_tts_failure_still_delivers_text(make_client):
    client = make_client(ScriptedLLM(text_reply(REPLY)), tts=RecordingTTS(fail=True))
    conv = client.post("/api/v1/conversations").json()
    body = client.post(
        f"/api/v1/conversations/{conv['id']}/messages", json={"text": "مرحبا"}
    ).json()
    assert body["reply"] == REPLY
    assert [e["code"] for e in body["errors"]] == ["external_service_error"]


def test_voice_catalog_and_cached_preview(make_client):
    tts = RecordingTTS()
    client = make_client(ScriptedLLM(), tts=tts)
    voices = client.get("/api/v1/voices").json()
    assert {v["id"]: v["provider_voice"] for v in voices} == {
        "female": "ar-EG-SalmaNeural",
        "male": "ar-EG-ShakirNeural",
    }
    first = client.get("/api/v1/voices/male/preview")
    second = client.get("/api/v1/voices/male/preview")
    assert first.headers["content-type"] == "audio/wav" and first.content == second.content
    assert len(tts.calls) == 1  # synthesised once, then cached
    assert client.get("/api/v1/voices/robot/preview").status_code == 404


def test_synthesize_endpoint(make_client):
    client = make_client(ScriptedLLM(), tts=RecordingTTS())
    response = client.post("/api/v1/tts/synthesize", json={"text": "أهلًا", "voice": "female"})
    assert response.status_code == 200 and response.content[:4] == b"RIFF"
    assert (
        client.post("/api/v1/tts/synthesize", json={"text": "x", "voice": "kid"}).status_code == 422
    )


def test_synthesize_without_tts_is_503(client):
    response = client.post("/api/v1/tts/synthesize", json={"text": "أهلًا"})
    assert response.status_code == 503


def test_barge_in_cancels_speech(make_client):
    tts = RecordingTTS(delay=5.0)
    client = make_client(ScriptedLLM(text_reply(REPLY)), tts=tts)
    conv = client.post("/api/v1/conversations").json()
    with client.websocket_connect(f"/ws/conversations/{conv['id']}") as ws:
        ws.receive_json()
        ws.send_json({"type": "user_text", "text": "مرحبا"})
        while ws.receive_json()["type"] != "final":
            pass
        ws.send_json({"type": "interrupt"})
        kinds = []
        while "interrupted" not in kinds:
            kinds.append(ws.receive_json()["type"])
    assert "audio_start" not in kinds


def test_voice_preview_uses_the_pronunciation_lexicon(make_client):
    """Regression: previews bypassed the lexicon, so the listener heard the old pronunciation."""
    tts = RecordingTTS()
    client = make_client(ScriptedLLM(), tts=tts)
    assert client.get("/api/v1/voices/female/preview").status_code == 200
    spoken = tts.calls[0][0]
    assert "أَأْدَرْ" in spoken and "إِزَّايْ" in spoken and "إِنَّهَارْدَهْ" in spoken
    assert "أقدر" not in spoken


def test_synthesize_endpoint_uses_the_pronunciation_lexicon(make_client):
    tts = RecordingTTS()
    client = make_client(ScriptedLLM(), tts=tts)
    client.post(
        "/api/v1/tts/synthesize", json={"text": "تقدر تدفع كاش عند الاستلام", "voice": "male"}
    )
    assert tts.calls[0][0] == "تِأْدَرْ تِدْفَعْ كَاشْ عَنْدْ الاِسْتِلَامْ"


def test_conversation_reply_is_spoken_respelled_but_shown_as_written(make_client):
    import json

    tts = RecordingTTS()
    client = make_client(ScriptedLLM(text_reply("أقدر أساعدك إزاي النهارده؟")), tts=tts)
    conv = client.post("/api/v1/conversations").json()
    final = None
    with client.websocket_connect(f"/ws/conversations/{conv['id']}") as ws:
        ws.receive_json()
        ws.send_json({"type": "user_text", "text": "أهلًا"})
        while True:
            message = ws.receive()
            if message.get("text"):
                event = json.loads(message["text"])
                if event["type"] == "final":
                    final = event["text"]
                if event["type"] == "turn_complete":
                    break
    spoken = " ".join(text for text, _ in tts.calls)
    assert "أَأْدَرْ" in spoken and "أقدر" not in spoken
    assert final == "أقدر أساعدك إزاي النهارده؟"  # the chat keeps normal spelling


def test_voice_preview_is_revalidated_not_cached_for_a_day(make_client):
    client = make_client(ScriptedLLM(), tts=RecordingTTS())
    first = client.get("/api/v1/voices/male/preview")
    assert first.headers["cache-control"] == "no-cache"
    again = client.get(
        "/api/v1/voices/male/preview", headers={"If-None-Match": first.headers["etag"]}
    )
    assert again.status_code == 304
