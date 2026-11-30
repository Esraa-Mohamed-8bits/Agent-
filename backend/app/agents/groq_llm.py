"""Groq chat-completions LLM provider (free tier), streaming with tool calls.

The agent graph stores history in the Anthropic Messages shape (content blocks
such as text / tool_use / tool_result). This adapter translates that history
to Groq's OpenAI-compatible chat format on the way out, and translates
streamed replies back into the same block shape. The graph, tools and tests
therefore stay provider-independent.
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

import httpx

from app.agents.llm import LLMResult, TextCallback
from app.agents.prompts import build_system_prompt
from app.core.config import Settings
from app.core.errors import ExternalServiceError, ServiceNotConfiguredError
from app.core.logging import log_event
from app.utils.http import KEEPALIVE

logger = logging.getLogger(__name__)

GROQ_BASE_URL = "https://api.groq.com/openai/v1"

# Some models occasionally continue a spoken answer with a raw JSON fragment
# (an imitation tool call), e.g. "...قول لي.\n\n{ \"name\": null". Text from a
# line that starts with "{" or "[" onward is never forwarded to speech.
_JSON_TAIL_RE = re.compile(r"(?:^|\n)[ \t]*[{\[]")


class SpeechTextGuard:
    """Forwards streamed text until a JSON-looking line starts, then drops the rest."""

    def __init__(self) -> None:
        self._raw = ""  # everything accepted so far (newlines included)
        self._forwarded = 0  # how much of _raw has been passed on
        self.truncated = False

    @property
    def text(self) -> str:
        return self._raw.strip()

    def accept(self, delta: str) -> str:
        if self.truncated:
            return ""
        raw = self._raw + delta
        match = _JSON_TAIL_RE.search(raw)
        if match:
            self.truncated = True
            raw = raw[: match.start()].rstrip()
            limit = len(raw)
        else:
            # Hold back a trailing "newline + whitespace": the next delta may open a JSON line.
            last_newline = raw.rfind("\n")
            held = last_newline != -1 and not raw[last_newline:].strip()
            limit = last_newline if held else len(raw)
        out = raw[self._forwarded : limit] if limit > self._forwarded else ""
        self._forwarded = max(self._forwarded, limit)
        self._raw = raw
        return out


_FINISH_TO_STOP = {
    "stop": "end_turn",
    "tool_calls": "tool_use",
    "length": "max_tokens",
    "content_filter": "refusal",
}


def model_options(model: str) -> dict[str, Any]:
    """Per-family request options that keep hidden reasoning short (latency)."""
    if model.startswith("openai/gpt-oss"):
        return {"reasoning_effort": "low", "include_reasoning": False}
    if model.startswith("qwen/"):
        return {"reasoning_effort": "none"}
    return {}


def to_openai_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": tool["name"],
                "description": tool["description"],
                "parameters": tool["input_schema"],
            },
        }
        for tool in tools
    ]


def to_openai_messages(system: str, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Translate Anthropic-shaped history into OpenAI chat messages."""
    out: list[dict[str, Any]] = [{"role": "system", "content": system}]
    for message in messages:
        content = message["content"]
        if isinstance(content, str):
            out.append({"role": message["role"], "content": content})
            continue
        if message["role"] == "assistant":
            text = "".join(b["text"] for b in content if b.get("type") == "text")
            calls = [
                {
                    "id": b["id"],
                    "type": "function",
                    "function": {
                        "name": b["name"],
                        "arguments": json.dumps(b.get("input", {}), ensure_ascii=False),
                    },
                }
                for b in content
                if b.get("type") == "tool_use"
            ]
            entry: dict[str, Any] = {"role": "assistant", "content": text or None}
            if calls:
                entry["tool_calls"] = calls
            if text or calls:
                out.append(entry)
            continue
        # User turn: tool results become `tool` messages, text stays a user message.
        texts: list[str] = []
        for block in content:
            if block.get("type") == "tool_result":
                result = block.get("content", "")
                if not isinstance(result, str):
                    result = json.dumps(result, ensure_ascii=False)
                if block.get("is_error"):
                    result = f"ERROR: {result}"
                out.append(
                    {"role": "tool", "tool_call_id": block["tool_use_id"], "content": result}
                )
            elif block.get("type") == "text":
                texts.append(block["text"])
        if texts:
            out.append({"role": "user", "content": "\n".join(texts)})
    return out


class _RateLimited(Exception):
    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class GroqLLM:
    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        base_url: str = GROQ_BASE_URL,
    ) -> None:
        self._settings = settings
        key = settings.groq_api_key.get_secret_value() if settings.groq_api_key else None
        self._api_key = key
        self.model = settings.groq_llm_model
        self.models = [settings.groq_llm_model] + [
            m for m in settings.groq_fallback_models if m != settings.groq_llm_model
        ]
        self._client = httpx.AsyncClient(
            limits=KEEPALIVE,
            base_url=base_url,
            timeout=httpx.Timeout(30.0, connect=5.0),
            transport=transport,
            headers={"Authorization": f"Bearer {key}"} if key else {},
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def warmup(self) -> None:
        """Open the TLS connection before the first user turn (best effort)."""
        if self._api_key:
            try:
                await self._client.get("/models")
            except httpx.HTTPError:
                pass

    def build_request(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], model: str | None = None
    ) -> dict[str, Any]:
        model = model or self.model
        return {
            "model": model,
            "messages": to_openai_messages(build_system_prompt(), messages),
            "tools": to_openai_tools(tools),
            "tool_choice": "auto",
            "max_completion_tokens": self._settings.groq_max_tokens,
            "temperature": 0.3,
            "stream": True,
            **model_options(model),
        }

    async def stream_turn(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], on_text: TextCallback
    ) -> LLMResult:
        if not self._api_key:
            raise ServiceNotConfiguredError("GROQ_API_KEY is not set")
        last_detail = ""
        empty: LLMResult | None = None
        for attempt, model in enumerate(self.models):
            try:
                result = await self._stream_once(model, messages, tools, on_text)
            except _RateLimited as exc:
                last_detail = exc.detail
                log_event(
                    logger,
                    "llm_rate_limited",
                    logging.WARNING,
                    model=model,
                    detail=exc.detail[:240],
                    next_model=self.models[attempt + 1] if attempt + 1 < len(self.models) else None,
                )
                continue
            if result.text or result.tool_uses or result.stop_reason != "end_turn":
                return result
            # Measured: some models (gpt-oss) occasionally return an empty answer after a
            # tool result. Nothing was spoken, so asking the next model is safe.
            empty = empty or result
            log_event(logger, "llm_empty_reply", logging.WARNING, model=model)
        if empty is not None:
            return empty
        raise ExternalServiceError(
            f"Groq rate limit reached on all models (free tier): {last_detail[:160]}",
            message_ar="الخدمة عليها ضغط دلوقتي، ممكن تحاول تاني بعد دقيقة؟",
        )

    async def _stream_once(
        self,
        model: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        on_text: TextCallback,
    ) -> LLMResult:
        body = self.build_request(messages, tools, model)
        guard = SpeechTextGuard()
        calls: dict[int, dict[str, str]] = {}
        finish: str | None = None
        usage: dict[str, Any] = {}
        started = time.perf_counter()
        try:
            async with self._client.stream("POST", "/chat/completions", json=body) as response:
                if response.status_code >= 400:
                    await response.aread()
                    self._raise_for_status(response)
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    chunk = json.loads(data)
                    if chunk.get("x_groq", {}).get("usage"):
                        usage = chunk["x_groq"]["usage"]
                    for choice in chunk.get("choices", []):
                        delta = choice.get("delta", {})
                        if delta.get("content"):
                            forwarded = guard.accept(delta["content"])
                            if forwarded:
                                await on_text(forwarded)
                        for call in delta.get("tool_calls") or []:
                            slot = calls.setdefault(
                                call["index"], {"id": "", "name": "", "args": ""}
                            )
                            slot["id"] = call.get("id") or slot["id"]
                            function = call.get("function") or {}
                            slot["name"] += function.get("name") or ""
                            slot["args"] += function.get("arguments") or ""
                        finish = choice.get("finish_reason") or finish
        except httpx.HTTPError as exc:
            raise ExternalServiceError(f"LLM request failed: {type(exc).__name__}") from exc
        except json.JSONDecodeError as exc:
            raise ExternalServiceError("LLM stream returned malformed data") from exc

        content: list[dict[str, Any]] = []
        text = guard.text.strip()
        if guard.truncated:
            log_event(logger, "llm_json_tail_dropped", logging.WARNING, model=model)
        if text:
            content.append({"type": "text", "text": text})
        for index in sorted(calls):
            slot = calls[index]
            try:
                arguments: Any = json.loads(slot["args"] or "{}")
            except json.JSONDecodeError:
                arguments = slot["args"]  # run_tool rejects non-dict input as INVALID_JSON
            content.append(
                {
                    "type": "tool_use",
                    "id": slot["id"] or f"call_{index}",
                    "name": slot["name"],
                    "input": arguments,
                }
            )
        stop_reason = "tool_use" if calls else _FINISH_TO_STOP.get(finish or "stop", "end_turn")
        log_event(
            logger,
            "llm_call",
            provider="groq",
            model=model,
            stop_reason=stop_reason,
            elapsed_ms=round((time.perf_counter() - started) * 1000, 1),
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
        )
        return LLMResult(
            content=content, text=text, stop_reason=stop_reason, usage={**usage, "model": model}
        )

    @staticmethod
    def _raise_for_status(response: httpx.Response) -> None:
        status = response.status_code
        try:
            detail = response.json().get("error", {}).get("message", "")
        except ValueError:
            detail = response.text[:200]
        if status in (401, 403):
            raise ServiceNotConfiguredError("Groq API key rejected")
        if status == 429:
            # Raised before any text was streamed, so retrying on another model is safe.
            raise _RateLimited(detail)
        raise ExternalServiceError(f"LLM error {status}: {detail[:160]}")
