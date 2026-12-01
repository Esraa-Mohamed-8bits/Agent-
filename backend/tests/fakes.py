"""Test doubles. Everything here is SIMULATED: no network, no real model."""

from __future__ import annotations

import itertools
from typing import Any

from app.agents.llm import LLMResult

_ids = itertools.count(1)


def text_reply(text: str) -> LLMResult:
    return LLMResult(content=[{"type": "text", "text": text}], text=text, stop_reason="end_turn")


def tool_call(name: str, args: dict[str, Any], preface: str = "") -> LLMResult:
    content: list[dict[str, Any]] = []
    if preface:
        content.append({"type": "text", "text": preface})
    content.append({"type": "tool_use", "id": f"toolu_{next(_ids)}", "name": name, "input": args})
    return LLMResult(content=content, text=preface, stop_reason="tool_use")


class ScriptedLLM:
    """Returns pre-scripted results in order and records every request it receives."""

    def __init__(self, *results: LLMResult) -> None:
        self.results = list(results)
        self.requests: list[list[dict[str, Any]]] = []

    async def stream_turn(self, messages, tools, on_text):
        self.requests.append([dict(m) for m in messages])
        result = self.results.pop(0)
        # Stream the text in small pieces like the real API.
        for i in range(0, len(result.text), 7):
            await on_text(result.text[i : i + 7])
        return result


class RecordingActions:
    def __init__(self, status: str = "sent") -> None:
        self.executed: list[dict[str, Any]] = []
        self.status = status

    async def execute(self, action, profile, conversation_id=None):
        self.executed.append(action)
        return {"status": self.status}


class MemoryEscalations:
    def __init__(self) -> None:
        self.tickets: list[tuple[str, dict[str, Any]]] = []

    async def create_escalation(self, conversation_id, ticket):
        self.tickets.append((conversation_id, ticket))


class RecordingTTS:
    """SIMULATED TTS: emits 3 small PCM chunks per clause and records the voice used."""

    name = "fake"

    def __init__(self, fail=False, delay=0.0):
        self.calls = []
        self.fail = fail
        self.delay = delay

    async def stream(self, text, voice):
        import asyncio

        from app.core.errors import ExternalServiceError

        self.calls.append((text, voice.id))
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.fail:
            raise ExternalServiceError("tts down")
        for _ in range(3):
            yield b"\x00\x10" * 240  # audible (amplitude 4096), not trimmed as silence
            await asyncio.sleep(0)

    async def aclose(self):
        pass
