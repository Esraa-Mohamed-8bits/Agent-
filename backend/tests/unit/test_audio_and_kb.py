import math
import struct

import pytest

from app.agents.knowledge import lookup_order, normalize_order_id
from app.agents.prompts import build_system_prompt
from app.agents.validators import FALLBACK_REPLY, validate_response
from app.utils.audio import (
    AudioFormatError,
    PcmAudio,
    has_speech_energy,
    pcm16_to_wav,
    wav_to_pcm16,
)


def _tone(seconds=0.5, rate=16000, amp=8000):
    return b"".join(
        struct.pack("<h", int(amp * math.sin(2 * math.pi * 300 * i / rate)))
        for i in range(int(seconds * rate))
    )


def test_wav_roundtrip_and_duration():
    pcm = _tone(0.5)
    audio = wav_to_pcm16(pcm16_to_wav(pcm))
    assert audio.pcm16 == pcm and audio.sample_rate == 16000
    assert audio.duration_s == pytest.approx(0.5)


def test_energy_gate():
    assert has_speech_energy(PcmAudio(_tone(0.5), 16000))
    assert not has_speech_energy(PcmAudio(b"\x00\x00" * 8000, 16000))
    assert not has_speech_energy(PcmAudio(_tone(0.1), 16000))  # too short


def test_bad_wav_rejected():
    with pytest.raises(AudioFormatError):
        wav_to_pcm16(b"garbage")
    with pytest.raises(AudioFormatError):
        pcm16_to_wav(b"\x00")


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("NV-10234", "NV-10234"),
        ("nv 10234", "NV-10234"),
        ("١٠٢٣٤", "NV-10234"),
        ("رقم الطلب NV10567", "NV-10567"),
        ("123", None),
    ],
)
def test_order_id_normalisation(raw, expected):
    assert normalize_order_id(raw) == expected


def test_lookup_order():
    assert lookup_order("NV-10234")["status"] == "اتشحن"
    assert lookup_order("NV-99999") == {
        "found": False,
        "order_id": "NV-99999",
        "error": "not_found",
    }
    assert lookup_order("abc")["error"] == "invalid_format"


def test_system_prompt_is_static_and_excludes_demo_orders():
    prompt = build_system_prompt()
    assert prompt == build_system_prompt()  # cache-stable
    assert "نيوروفا" in prompt and "NV-10567" not in prompt  # orders only via the tool


def test_validator():
    assert validate_response("").text == FALLBACK_REPLY
    leaked = validate_response("المفتاح sk-ant-abcdefgh12345678")
    assert "sk-ant" not in leaked.text and "sensitive_data_redacted" in leaked.issues
    readback = validate_response("هبعته على ahmed@example.com، صح؟")
    assert "ahmed@example.com" in readback.text and readback.ok  # customer readback allowed
    assert "unsupported_promise" in validate_response("متقلقش هنعوضك").issues
