"""Claude client wrapper: one streaming request per agent step.

* Official `anthropic` SDK (async), one client per process (connection reuse).
* The static prefix (tools + system prompt) is cached with `cache_control`.
  Top-level automatic caching also caches the growing conversation.
* Effort defaults to `low`, which suits short spoken replies. On Claude Opus 5.5
  thinking cannot be disabled; effort is the latency lever.
* Server-side refusal fallback (`fallbacks: "default"`) is enabled on models
  that support it.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

import anthropic

from app.agents.prompts import build_system_prompt
from app.core.config import Settings
from app.core.errors import ExternalServiceError, ServiceNotConfiguredError
from app.core.logging import log_event

logger = logging.getLogger(__name__)

TextCallback = Callable[[str], Awaitable[None]]

_FALLBACK_BETA = "server-side-fallback-2026-07-01"
_MODELS_WITH_SERVER_FALLBACK = frozenset(
    {
        "claude-opus-5-5",
        "claude-opus-5",
        "claude-sonnet-5-5",
        "claude-fable-5-1",
        "claude-fable-5-2",
    }
)


@dataclass
class LLMResult:
    content: list[dict[str, Any]]
    text: str
    stop_reason: str | None
    usage: dict[str, Any] = field(default_factory=dict)

    @property
    def tool_uses(self) -> list[dict[str, Any]]:
        return [b for b in self.content if b.get("type") == "tool_use"]


class LLM(Protocol):
    async def stream_turn(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], on_text: TextCallback
    ) -> LLMResult: ...


class ClaudeLLM:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client: anthropic.AsyncAnthropic | None = None

    def _get_client(self) -> anthropic.AsyncAnthropic:
        if self._client is None:
            api_key = self._settings.anthropic_api_key
            if api_key is None:
                raise ServiceNotConfiguredError("ANTHROPIC_API_KEY is not set")
            self._client = anthropic.AsyncAnthropic(
                api_key=api_key.get_secret_value(),
                max_retries=1,
                timeout=anthropic.Timeout(30.0, connect=5.0),
            )
        return self._client

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.close()

    def _request_kwargs(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> dict[str, Any]:
        model = self._settings.llm_model
        kwargs: dict[str, Any] = {
            "model": model,
            "max_tokens": self._settings.llm_max_tokens,
            "system": [
                {
                    "type": "text",
                    "text": build_system_prompt(),
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            "tools": tools,
            "messages": messages,
            "output_config": {"effort": self._settings.llm_effort},
            "cache_control": {"type": "ephemeral"},
        }
        if model in _MODELS_WITH_SERVER_FALLBACK:
            kwargs["betas"] = [_FALLBACK_BETA]
            kwargs["fallbacks"] = "default"
        return kwargs

    async def stream_turn(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], on_text: TextCallback
    ) -> LLMResult:
        client = self._get_client()
        parts: list[str] = []
        try:
            async with client.beta.messages.stream(
                **self._request_kwargs(messages, tools)
            ) as stream:
                async for event in stream:
                    if event.type == "text":
                        parts.append(event.text)
                        await on_text(event.text)
                final = await stream.get_final_message()
        except anthropic.AuthenticationError as exc:
            raise ServiceNotConfiguredError("Anthropic API key rejected") from exc
        except (anthropic.APIConnectionError, anthropic.RateLimitError) as exc:
            raise ExternalServiceError(f"LLM unavailable: {type(exc).__name__}") from exc
        except anthropic.APIStatusError as exc:
            raise ExternalServiceError(f"LLM error {exc.status_code}") from exc
        except ValueError as exc:
            # The SDK could not parse a streamed tool input at all.
            raise ExternalServiceError("LLM returned unparseable tool input") from exc

        content = [
            block.to_dict(exclude_none=True)
            for block in final.content
            if block.type in ("text", "tool_use", "thinking", "redacted_thinking")
        ]
        usage = {
            "input_tokens": final.usage.input_tokens,
            "output_tokens": final.usage.output_tokens,
            "cache_read_input_tokens": getattr(final.usage, "cache_read_input_tokens", None),
            "cache_creation_input_tokens": getattr(
                final.usage, "cache_creation_input_tokens", None
            ),
        }
        if final.stop_reason == "refusal":
            log_event(
                logger,
                "llm_refusal",
                logging.WARNING,
                category=getattr(getattr(final, "stop_details", None), "category", None),
            )
        log_event(logger, "llm_call", model=final.model, stop_reason=final.stop_reason, **usage)
        return LLMResult(
            content=content, text="".join(parts), stop_reason=final.stop_reason, usage=usage
        )
