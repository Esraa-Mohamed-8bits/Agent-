"""Audio helpers (stdlib only): WAV encode/decode, duration and a silence gate."""

from __future__ import annotations

import io
import math
import struct
import wave
from dataclasses import dataclass

STT_SAMPLE_RATE = 16_000


class AudioFormatError(ValueError):
    pass


@dataclass
class PcmAudio:
    pcm16: bytes  # little-endian signed 16-bit, mono
    sample_rate: int

    @property
    def duration_s(self) -> float:
        return len(self.pcm16) / 2 / self.sample_rate


def pcm16_to_wav(pcm16: bytes, sample_rate: int = STT_SAMPLE_RATE) -> bytes:
    if len(pcm16) % 2:
        raise AudioFormatError("PCM16 payload must have an even number of bytes")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm16)
    return buffer.getvalue()


def wav_to_pcm16(data: bytes) -> PcmAudio:
    """Decode a 16-bit PCM WAV (mono or stereo, which is downmixed)."""
    try:
        with wave.open(io.BytesIO(data), "rb") as wav:
            channels, width, rate = wav.getnchannels(), wav.getsampwidth(), wav.getframerate()
            frames = wav.readframes(wav.getnframes())
    except (wave.Error, EOFError) as exc:
        raise AudioFormatError(f"not a valid WAV file: {exc}") from exc
    if width != 2:
        raise AudioFormatError("only 16-bit PCM WAV is supported")
    if channels == 2:
        samples = struct.unpack(f"<{len(frames) // 2}h", frames)
        mono = [(samples[i] + samples[i + 1]) // 2 for i in range(0, len(samples) - 1, 2)]
        frames = struct.pack(f"<{len(mono)}h", *mono)
    elif channels != 1:
        raise AudioFormatError("only mono or stereo audio is supported")
    return PcmAudio(frames, rate)


def rms_dbfs(pcm16: bytes) -> float:
    count = len(pcm16) // 2
    if count == 0:
        return -math.inf
    samples = struct.unpack(f"<{count}h", pcm16[: count * 2])
    mean_square = sum(s * s for s in samples) / count
    return -math.inf if mean_square == 0 else 10 * math.log10(mean_square / 32768.0**2)


def has_speech_energy(audio: PcmAudio, threshold_dbfs: float = -50.0, min_s: float = 0.25) -> bool:
    """Cheap server-side gate that rejects empty or near-silent uploads before STT.

    Real endpointing is done by Silero VAD in the browser. This gate only stops
    obviously silent audio from costing an STT call.
    """
    return audio.duration_s >= min_s and rms_dbfs(audio.pcm16) > threshold_dbfs
