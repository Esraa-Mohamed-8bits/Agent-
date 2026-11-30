"""End-to-end voice latency benchmark over the real WebSocket API.

For every WAV utterance (16 kHz mono PCM16) in DATA_DIR, the benchmark
starts a fresh conversation, sends the audio as one binary frame (what the
browser sends when its VAD detects end of speech), and measures:

* e2e_ms: upload finished → first reply-audio byte received (client clock)
* the server's per-stage metrics from `turn_complete`

What this does NOT include, and how the report accounts for it:
* VAD end-of-speech hangover in the browser (configured `redemptionMs`, added
  separately in docs/benchmarks.md);
* browser playback start (WebAudio scheduling, typically tens of ms);
* client upload time on a real network (here the client is on localhost).

Usage (server running):  python scripts/benchmark_latency.py DATA_DIR [runs] [voice] [url]
Example: python scripts/benchmark_latency.py evaluation/datasets/synthetic 3 male
"""

from __future__ import annotations

import asyncio
import json
import statistics
import sys
import time
import urllib.request
import wave
from pathlib import Path

import websockets


def _create_conversation(base: str, voice: str) -> str:
    request = urllib.request.Request(
        f"{base}/api/v1/conversations",
        data=json.dumps({"voice": voice}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request) as response:
        return json.load(response)["id"]


async def one_turn(base: str, ws_base: str, pcm: bytes, voice: str) -> dict:
    conversation_id = _create_conversation(base, voice)
    async with websockets.connect(
        f"{ws_base}/ws/conversations/{conversation_id}", max_size=None
    ) as ws:
        await ws.recv()  # ready
        await ws.send(pcm)
        sent_at = time.perf_counter()
        first_audio = None
        result: dict = {"errors": []}
        while True:
            message = await ws.recv()
            if isinstance(message, bytes):
                if first_audio is None:
                    first_audio = (time.perf_counter() - sent_at) * 1000
                continue
            event = json.loads(message)
            kind = event["type"]
            if kind == "transcript":
                result["transcript"] = event["text"]
            elif kind == "final":
                result["reply"] = event["text"]
            elif kind in ("error", "tts_error"):
                result["errors"].append(event.get("code"))
            elif kind == "turn_complete":
                result["metrics"] = event["metrics"]
            elif (
                kind == "state" and event.get("state") == "idle" and "metrics" in result
            ):
                break
            elif kind == "no_speech":
                result["errors"].append("no_speech")
                break
        result["e2e_ms"] = first_audio
        return result


def _pctl(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[
        max(0, min(len(ordered) - 1, int(round(q * len(ordered) + 0.5)) - 1))
    ]


async def main(data: Path, runs: int, voice: str, base: str) -> None:
    ws_base = base.replace("http", "ws", 1)
    e2e_all: list[float] = []
    print(
        "| clip | run | e2e ms | stt | llm 1st token | 1st clause | tts 1st audio | "
        "server→1st audio | reply |"
    )
    print("|---|---|---|---|---|---|---|---|---|")
    for wav_path in sorted(data.glob("*.wav")):
        with wave.open(str(wav_path)) as wav:
            assert wav.getframerate() == 16000 and wav.getsampwidth() == 2
            pcm = wav.readframes(wav.getnframes())
        for run in range(1, runs + 1):
            r = await one_turn(base, ws_base, pcm, voice)
            m = r.get("metrics", {})
            if r["e2e_ms"] is not None:
                e2e_all.append(r["e2e_ms"])
            fmt = lambda v: "-" if v is None else f"{v:.0f}"  # noqa: E731
            print(
                f"| {wav_path.stem} | {run} | {fmt(r['e2e_ms'])} | {fmt(m.get('stt_ms'))} | "
                f"{fmt(m.get('llm_first_token_ms'))} | {fmt(m.get('first_clause_ms'))} | "
                f"{fmt(m.get('tts_first_audio_ms'))} | {fmt(m.get('server_to_first_audio_ms'))} | "
                f"{(r.get('reply') or ','.join(r['errors']))[:70]} |"
            )
            await asyncio.sleep(12)  # free-tier tokens-per-minute budget
    if e2e_all:
        print(
            f"\nvoice={voice} turns={len(e2e_all)} e2e_ms p50={statistics.median(e2e_all):.0f} "
            f"p90={_pctl(e2e_all, 0.9):.0f} max={max(e2e_all):.0f}"
        )


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    asyncio.run(
        main(
            Path(args[0]),
            int(args[1]) if len(args) > 1 else 3,
            args[2] if len(args) > 2 else "female",
            args[3] if len(args) > 3 else "http://127.0.0.1:8000",
        )
    )
