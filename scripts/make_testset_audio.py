"""Synthesise the evaluation test set with Microsoft neural voices (SYNTHETIC audio).

Writes OUT_DIR/<id>__<voice>.wav (16 kHz mono PCM16) for every single-turn item
and every voice given. Synthetic speech is cleaner than real callers: WER on
it is optimistic, and it is also a TTS→STT intelligibility measure.

Usage: python scripts/make_testset_audio.py OUT_DIR [voice ...]
       (default voices: ar-EG-SalmaNeural ar-EG-ShakirNeural)
Set NEUROVA_CA_BUNDLE behind a TLS-inspecting proxy. Needs edge-tts and ffmpeg.
"""

import asyncio
import json
import os
import ssl
import subprocess
import sys
from pathlib import Path

import edge_tts
import edge_tts.communicate as communicate

TESTSET = (
    Path(__file__).resolve().parents[1] / "evaluation" / "datasets" / "testset.json"
)


async def synth(text: str, voice: str, target: Path) -> None:
    mp3 = target.with_suffix(".mp3")
    for attempt in range(3):
        try:
            await edge_tts.Communicate(text, voice).save(str(mp3))
            break
        except Exception:
            if attempt == 2:
                raise
            await asyncio.sleep(2)
    await asyncio.to_thread(
        subprocess.run,
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(mp3),
            "-ac",
            "1",
            "-ar",
            "16000",
            "-sample_fmt",
            "s16",
            str(target),
        ],
        check=True,
    )
    mp3.unlink()


async def main(out: Path, voices: list[str]) -> None:
    if bundle := os.environ.get("NEUROVA_CA_BUNDLE"):
        communicate.SSL_CTX = ssl.create_default_context(cafile=bundle)
    out.mkdir(parents=True, exist_ok=True)
    items = json.loads(TESTSET.read_text(encoding="utf-8"))["single_turn"]
    for item in items:
        for voice in voices:
            target = out / f"{item['id']}__{voice}.wav"
            if not target.exists():
                await synth(item["text"], voice, target)
    print(f"{len(list(out.glob('*.wav')))} clips in {out}")


if __name__ == "__main__":
    voices = sys.argv[2:] or ["ar-EG-SalmaNeural", "ar-EG-ShakirNeural"]
    asyncio.run(main(Path(sys.argv[1]), voices))
