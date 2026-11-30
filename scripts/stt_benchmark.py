"""Measure real STT latency and WER on a folder of NAME.wav + NAME.txt pairs.

Usage (from backend/): PYTHONPATH=. python ../scripts/stt_benchmark.py DATA_DIR [runs]
Needs GROQ_API_KEY (any placeholder when the key is injected by a proxy).
"""

import asyncio
import os
import statistics
import sys
from pathlib import Path

from app.speech.stt.groq_whisper import GroqWhisperSTT
from app.utils.arabic import word_error_rate
from app.utils.audio import wav_to_pcm16

MODELS = ("whisper-large-v3-turbo", "whisper-large-v3")


async def main(data: Path, runs: int) -> None:
    print("| model | clip | audio s | latency ms (runs) | median ms | WER |")
    print("|---|---|---|---|---|---|")
    for model in MODELS:
        stt = GroqWhisperSTT(os.environ.get("GROQ_API_KEY", "proxy-injected"), model)
        for wav_path in sorted(data.glob("*.wav")):
            wav = wav_path.read_bytes()
            ref = wav_path.with_suffix(".txt").read_text(encoding="utf-8")
            duration = wav_to_pcm16(wav).duration_s
            results = [await stt.transcribe(wav, duration) for _ in range(runs)]
            latencies = [round(r.latency_ms) for r in results]
            wer = word_error_rate(ref, results[-1].text)
            print(
                f"| {model} | {wav_path.stem} | {duration:.1f} | {latencies} | "
                f"{statistics.median(latencies):.0f} | {wer:.2f} |"
            )
        await stt.aclose()


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 3))
