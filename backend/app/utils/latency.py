"""Per-turn latency instrumentation.

A `LatencyTracker` records monotonic timestamps for named pipeline marks and
derives the stage durations reported in benchmarks. The first occurrence of
a mark wins, so streaming code can call `mark()` on every chunk without
moving the timestamp.
"""

from __future__ import annotations

import math
import time
from collections import deque
from dataclasses import dataclass, field
from statistics import median
from typing import ClassVar

# Ordered pipeline marks (see docs/architecture.md §4.4)
AUDIO_RECEIVED = "audio_received"
STT_DONE = "stt_done"
LLM_FIRST_TOKEN = "llm_first_token"
FIRST_CLAUSE_READY = "first_clause_ready"
TTS_FIRST_AUDIO = "tts_first_audio"
AUDIO_FIRST_BYTE_SENT = "audio_first_byte_sent"
LLM_DONE = "llm_done"
TURN_DONE = "turn_done"


@dataclass
class LatencyTracker:
    turn_id: str
    _clock: ClassVar = staticmethod(time.perf_counter)
    marks: dict[str, float] = field(default_factory=dict)

    def mark(self, name: str) -> None:
        self.marks.setdefault(name, self._clock())

    def ms_between(self, start: str, end: str) -> float | None:
        if start in self.marks and end in self.marks:
            return round((self.marks[end] - self.marks[start]) * 1000, 1)
        return None

    def stages(self) -> dict[str, float | None]:
        """Stage durations in milliseconds (None when a stage did not happen)."""
        llm_start = STT_DONE if STT_DONE in self.marks else AUDIO_RECEIVED
        return {
            "stt_ms": self.ms_between(AUDIO_RECEIVED, STT_DONE),
            "llm_first_token_ms": self.ms_between(llm_start, LLM_FIRST_TOKEN),
            "llm_total_ms": self.ms_between(llm_start, LLM_DONE),
            "first_clause_ms": self.ms_between(LLM_FIRST_TOKEN, FIRST_CLAUSE_READY),
            "tts_first_audio_ms": self.ms_between(FIRST_CLAUSE_READY, TTS_FIRST_AUDIO),
            "server_to_first_audio_ms": self.ms_between(AUDIO_RECEIVED, AUDIO_FIRST_BYTE_SENT),
        }


class LatencyStats:
    """Rolling window of recent turns for the /metrics endpoint."""

    def __init__(self, window: int = 500) -> None:
        self._turns: deque[dict[str, float | None]] = deque(maxlen=window)

    def add(self, stages: dict[str, float | None]) -> None:
        self._turns.append(stages)

    def summary(self) -> dict[str, dict[str, float | int]]:
        keys = {k for turn in self._turns for k in turn}
        result: dict[str, dict[str, float | int]] = {}
        for key in sorted(keys):
            values = sorted(v for t in self._turns if (v := t.get(key)) is not None)
            if not values:
                continue
            result[key] = {
                "count": len(values),
                "p50": median(values),
                "p90": _percentile(values, 0.90),
                "max": values[-1],
            }
        return result


def _percentile(sorted_values: list[float], q: float) -> float:
    """Nearest-rank percentile on a sorted list."""
    rank = math.ceil(q * len(sorted_values))
    index = max(0, min(len(sorted_values) - 1, rank - 1))
    return sorted_values[index]
