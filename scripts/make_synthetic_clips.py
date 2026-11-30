"""Generate SYNTHETIC Arabic test clips (Microsoft neural voices via edge-tts).

Synthetic speech is cleaner than real callers, so WER measured on these clips
is optimistic. They are a smoke test, not a substitute for the recorded
human test set (Phase 6).

Usage: python scripts/make_synthetic_clips.py OUT_DIR
Requires: pip install edge-tts ; ffmpeg on PATH.
In a proxied environment, set NEUROVA_CA_BUNDLE to the proxy CA bundle.
"""

import asyncio
import os
import ssl
import subprocess
import sys
from pathlib import Path

import edge_tts
import edge_tts.communicate as communicate

SAMPLES = {
    "eg1": ("ar-EG-SalmaNeural", "عايز أعرف الأوردر بتاعي رقم NV-10234 اتأخر ليه؟"),
    "eg2": ("ar-EG-ShakirNeural", "الشحن للإسكندرية بياخد قد إيه وبكام؟"),
    "msa1": (
        "ar-SA-HamedNeural",
        "أريد إلغاء الطلب من فضلك، هل يمكنني استرداد المبلغ؟",
    ),
}


async def main(out: Path) -> None:
    if bundle := os.environ.get("NEUROVA_CA_BUNDLE"):
        communicate.SSL_CTX = ssl.create_default_context(cafile=bundle)
    out.mkdir(parents=True, exist_ok=True)
    for name, (voice, text) in SAMPLES.items():
        mp3 = out / f"{name}.mp3"
        await edge_tts.Communicate(text, voice).save(str(mp3))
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
                str(out / f"{name}.wav"),
            ],
            check=True,
        )
        (out / f"{name}.txt").write_text(text, encoding="utf-8")
        print("wrote", name)


if __name__ == "__main__":
    asyncio.run(
        main(
            Path(sys.argv[1] if len(sys.argv) > 1 else "evaluation/datasets/synthetic")
        )
    )
