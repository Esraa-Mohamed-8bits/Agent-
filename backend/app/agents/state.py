"""Shared LangGraph state for one conversation (thread_id = conversation_id)."""

from __future__ import annotations

from typing import Annotated, Any, TypedDict

Message = dict[str, Any]


class ReplaceMessages(list):
    """Marker: a node returning this replaces the history instead of appending."""


def merge_messages(left: list[Message] | None, right: list[Message] | None) -> list[Message]:
    if isinstance(right, ReplaceMessages):
        return list(right)
    return (left or []) + (right or [])


class AgentState(TypedDict, total=False):
    # Conversation memory (Anthropic Messages format)
    messages: Annotated[list[Message], merge_messages]
    customer_profile: dict[str, Any]
    pending_action: dict[str, Any] | None
    escalation: dict[str, Any] | None

    # Per-turn input
    user_text: str
    confirm_decision: str | None  # "yes" / "no" from a UI button, bypasses speech parsing

    # Per-turn working fields (reset in `preprocess`)
    intent: str
    dialect: str
    route: str
    turn_text: str
    tool_rounds: int
    stop_reason: str | None
    response_text: str
    validation_issues: list[str]
    models_used: list[str]
    escalated_this_turn: bool


ALLOWED_HISTORY_BLOCKS = frozenset({"text", "tool_use", "tool_result"})


def strip_thinking(messages: list[Message]) -> list[Message]:
    """Drop thinking blocks from completed turns.

    Removing *all* earlier thinking blocks keeps the history valid under the
    model's history-editing check (unlike editing or deleting from the middle).
    It also lets us trim old turns safely.
    """
    cleaned: list[Message] = []
    for message in messages:
        content = message["content"]
        if isinstance(content, list):
            content = [b for b in content if b.get("type") in ALLOWED_HISTORY_BLOCKS]
            if not content:
                continue
        cleaned.append({"role": message["role"], "content": content})
    return cleaned


def _is_plain_user_turn(message: Message) -> bool:
    if message["role"] != "user":
        return False
    content = message["content"]
    if isinstance(content, str):
        return True
    return all(block.get("type") == "text" for block in content)


def trim_history(messages: list[Message], max_turns: int) -> list[Message]:
    """Keep roughly the last `max_turns` user turns.

    The cut always lands on a plain user message, so tool_use/tool_result pairs
    stay intact. To keep the prompt-cache prefix stable, trimming happens in
    batches: only once history exceeds 1.5× the limit.
    """
    user_turn_indexes = [i for i, m in enumerate(messages) if _is_plain_user_turn(m)]
    if len(user_turn_indexes) <= int(max_turns * 1.5):
        return messages
    return messages[user_turn_indexes[-max_turns] :]


def append_user_text(messages: list[Message], text: str) -> list[Message]:
    """Messages to append for a new user utterance (merging into a trailing user turn)."""
    if messages and messages[-1]["role"] == "user":
        last = messages[-1]
        content = last["content"]
        blocks = [{"type": "text", "text": content}] if isinstance(content, str) else list(content)
        return ReplaceMessages(
            messages[:-1] + [{"role": "user", "content": [*blocks, {"type": "text", "text": text}]}]
        )
    return [{"role": "user", "content": text}]
