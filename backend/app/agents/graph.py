"""LangGraph workflow for one conversational turn.

    START → preprocess ─┬─(pending action + yes/no)→ confirm_action ──────────→ validate → END
                        └─→ agent ⇄ tools (≤ MAX_TOOL_ROUNDS) ─────────────────→ validate → END

Only `agent` calls the LLM, so a turn without tools makes exactly one LLM
request. Text deltas, clauses and tool events are emitted through LangGraph's
custom stream so the voice pipeline can start TTS before the turn finishes.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Protocol

from langchain_core.runnables import RunnableConfig
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.types import Checkpointer

from app.agents.intent import Intent, classify_confirmation, classify_intent
from app.agents.llm import LLM
from app.agents.state import (
    AgentState,
    ReplaceMessages,
    append_user_text,
    strip_thinking,
    trim_history,
)
from app.agents.tools import TOOL_DEFINITIONS, EscalationSink, run_tool
from app.agents.validators import FALLBACK_REPLY, claims_escalation, validate_response
from app.core.errors import NeurovaError
from app.core.logging import log_event
from app.utils.arabic import clean_transcript, detect_dialect

logger = logging.getLogger(__name__)

MAX_TOOL_ROUNDS = 3


class ActionExecutor(Protocol):
    """Sends confirmed outbound messages (implemented by the integrations layer)."""

    async def execute(
        self, action: dict[str, Any], profile: dict[str, Any], conversation_id: str | None = None
    ) -> dict[str, Any]: ...


@dataclass
class AgentDeps:
    llm: LLM
    actions: ActionExecutor
    escalations: EscalationSink | None = None
    history_max_turns: int = 12


def _deps(config: RunnableConfig) -> AgentDeps:
    return config["configurable"]["deps"]


def _conversation_id(config: RunnableConfig) -> str:
    return config["configurable"]["thread_id"]


# ─── Nodes ────────────────────────────────────────────────────────────────


async def preprocess(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    text = clean_transcript(state.get("user_text", ""))
    decision = state.get("confirm_decision")
    pending = state.get("pending_action")

    intent = classify_intent(text) if text else Intent.OTHER
    if pending:
        confirmation = {"yes": Intent.CONFIRM_YES, "no": Intent.CONFIRM_NO}.get(
            decision or "", classify_confirmation(text, pending.get("kind")) if text else None
        )
        if confirmation is not None:
            intent = confirmation

    history = strip_thinking(state.get("messages", []))
    history = trim_history(history, _deps(config).history_max_turns)

    route = "confirm" if pending and intent in (Intent.CONFIRM_YES, Intent.CONFIRM_NO) else "agent"
    update: dict[str, Any] = {
        "intent": intent.value,
        "dialect": detect_dialect(text) if text else "unknown",
        "route": route,
        "turn_text": "",
        "models_used": [],
        "escalated_this_turn": False,
        "tool_rounds": 0,
        "stop_reason": None,
        "response_text": "",
        "validation_issues": [],
        "confirm_decision": None,
    }
    if route == "agent":
        update["messages"] = ReplaceMessages(_with_user_text(history, text))
    else:
        update["messages"] = ReplaceMessages(history)
    return update


def _with_user_text(history: list[dict[str, Any]], text: str) -> list[dict[str, Any]]:
    addition = append_user_text(history, text or "(صمت)")
    return list(addition) if isinstance(addition, ReplaceMessages) else history + addition


_ACTION_WORDING: dict[str, dict[str, str]] = {
    "email": {
        "done": "تمام، الإيميل اتبعت بنجاح. أقدر أساعدك في حاجة تانية؟",
        "declined": "تمام، مش هبعت الإيميل. أقدر أساعدك في حاجة تانية؟",
        "failed": "للأسف ماقدرتش أبعت الإيميل دلوقتي.",
    },
    "telegram": {
        "done": "تمام، رسالة التليجرام اتبعتت بنجاح. أقدر أساعدك في حاجة تانية؟",
        "declined": "تمام، مش هبعت رسالة التليجرام. أقدر أساعدك في حاجة تانية؟",
        "failed": "للأسف ماقدرتش أبعت رسالة التليجرام دلوقتي.",
    },
    "cancel_order": {
        "done": "تمام، الطلب اتلغى. أقدر أساعدك في حاجة تانية؟",
        "declined": "تمام، مش هلغي الطلب. أقدر أساعدك في حاجة تانية؟",
        "failed": "للأسف ماقدرتش ألغي الطلب دلوقتي.",
    },
}


async def confirm_action(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    writer = get_stream_writer()
    action = state["pending_action"] or {}
    profile = state.get("customer_profile", {})
    user_said = state.get("user_text") or ("نعم" if state["intent"] == Intent.CONFIRM_YES else "لا")
    wording = _ACTION_WORDING.get(action.get("kind", ""), _ACTION_WORDING["email"])

    if state["intent"] == Intent.CONFIRM_NO:
        reply = wording["declined"]
        result: dict[str, Any] = {"status": "cancelled"}
    else:
        try:
            result = await _deps(config).actions.execute(action, profile, _conversation_id(config))
            if result.get("status") in ("sent", "done"):
                # The executor may supply the exact spoken outcome (e.g. refund timing).
                reply = result.get("message_ar") or wording["done"]
            else:
                reply = wording["failed"]
        except NeurovaError as exc:
            result = {"status": "failed", "error": exc.code}
            reply = f"{wording['failed']} {exc.message_ar}"
    log_event(
        logger,
        "action_resolved",
        action_id=action.get("id"),
        kind=action.get("kind"),
        status=result.get("status"),
    )
    writer({"type": "action_result", "action_id": action.get("id"), **result})
    writer({"type": "text_delta", "text": reply})
    return {
        "pending_action": None,
        "turn_text": reply,
        "messages": ReplaceMessages(
            _with_user_text(state.get("messages", []), user_said)
            + [{"role": "assistant", "content": reply}]
        ),
    }


async def agent(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    writer = get_stream_writer()
    previous = state.get("turn_text", "")
    # A second LLM round (after a tool) continues the spoken text: keep a space between them.
    separator = " " if previous and not previous[-1].isspace() else ""
    started = False

    async def on_text(delta: str) -> None:
        nonlocal started
        if not started and separator:
            delta = separator + delta
        started = True
        writer({"type": "text_delta", "text": delta})

    try:
        result = await _deps(config).llm.stream_turn(state["messages"], TOOL_DEFINITIONS, on_text)
    except NeurovaError as exc:
        writer({"type": "error", "code": exc.code, "message_ar": exc.message_ar})
        # Keep history valid: answer the user turn with the spoken apology.
        return {
            "messages": [{"role": "assistant", "content": exc.message_ar}],
            "turn_text": state.get("turn_text", "") + exc.message_ar,
            "stop_reason": "error",
        }
    if result.stop_reason == "refusal":
        content = [b for b in result.content if b.get("type") != "tool_use"] or [
            {"type": "text", "text": FALLBACK_REPLY}
        ]
        return {
            "messages": [{"role": "assistant", "content": content}],
            "stop_reason": "refusal",
            "turn_text": state.get("turn_text", "") + result.text,
        }
    return {
        "messages": [{"role": "assistant", "content": result.content}],
        "turn_text": previous + (separator if result.text else "") + result.text,
        "stop_reason": result.stop_reason,
        "models_used": [*state.get("models_used", []), str(result.usage.get("model", "?"))],
    }


async def tools(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    writer = get_stream_writer()
    deps = _deps(config)
    last = state["messages"][-1]
    profile = dict(state.get("customer_profile", {}))
    update: dict[str, Any] = {}
    results: list[dict[str, Any]] = []

    for block in (b for b in last["content"] if b.get("type") == "tool_use"):
        writer({"type": "tool_call", "name": block["name"]})
        outcome = await run_tool(
            block["name"],
            block.get("input"),
            conversation_id=_conversation_id(config),
            profile=profile,
            escalations=deps.escalations,
        )
        if outcome.profile_update:
            profile.update(outcome.profile_update)
        if outcome.pending_action:
            update["pending_action"] = outcome.pending_action
            writer({"type": "pending_action", "action": outcome.pending_action})
        if outcome.escalation:
            update["escalation"] = outcome.escalation
            update["escalated_this_turn"] = True
            writer({"type": "escalated", "ticket": outcome.escalation})
        content = outcome.content
        results.append(
            {
                "type": "tool_result",
                "tool_use_id": block["id"],
                "content": content if isinstance(content, str) else _json(content),
                **({"is_error": True} if outcome.is_error else {}),
            }
        )

    # All results go back in ONE user message (keeps parallel tool use working).
    update["messages"] = [{"role": "user", "content": results}]
    update["customer_profile"] = profile
    update["tool_rounds"] = state.get("tool_rounds", 0) + 1
    return update


async def validate(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    writer = get_stream_writer()
    result = validate_response(state.get("turn_text", ""))
    update: dict[str, Any] = {}
    if claims_escalation(result.text) and not state.get("escalated_this_turn"):
        # Measured: a model said "I've transferred you to a specialist" without calling
        # the tool. The words were already spoken, so make them true: file the ticket.
        result.issues.append("escalation_claim_without_tool")
        outcome = await run_tool(
            "escalate_to_human",
            {
                "reason": "agent told the customer they were escalated",
                "summary": (state.get("user_text") or "")[:1500] or "(no text)",
                "priority": "normal",
            },
            conversation_id=_conversation_id(config),
            profile=state.get("customer_profile", {}),
            escalations=_deps(config).escalations,
        )
        if outcome.escalation:
            update["escalation"] = outcome.escalation
            writer({"type": "escalated", "ticket": outcome.escalation, "auto": True})
    if result.issues:
        log_event(logger, "response_validation", logging.WARNING, issues=result.issues)
    writer({"type": "final", "text": result.text, "issues": result.issues})
    return {**update, "response_text": result.text, "validation_issues": result.issues}


# ─── Routing ──────────────────────────────────────────────────────────────


def _after_preprocess(state: AgentState) -> str:
    return "confirm_action" if state["route"] == "confirm" else "agent"


def _after_agent(state: AgentState) -> str:
    if state.get("stop_reason") == "tool_use":
        return "tools"
    return "validate"


def _after_tools(state: AgentState) -> str:
    return "agent" if state.get("tool_rounds", 0) < MAX_TOOL_ROUNDS else "validate"


def _json(value: Any) -> str:
    import json

    return json.dumps(value, ensure_ascii=False)


def build_graph(checkpointer: Checkpointer | None = None):
    builder = StateGraph(AgentState)
    builder.add_node("preprocess", preprocess)
    builder.add_node("confirm_action", confirm_action)
    builder.add_node("agent", agent)
    builder.add_node("tools", tools)
    builder.add_node("validate", validate)
    builder.add_edge(START, "preprocess")
    builder.add_conditional_edges("preprocess", _after_preprocess, ["confirm_action", "agent"])
    builder.add_edge("confirm_action", "validate")
    builder.add_conditional_edges("agent", _after_agent, ["tools", "validate"])
    builder.add_conditional_edges("tools", _after_tools, ["agent", "validate"])
    builder.add_edge("validate", END)
    return builder.compile(checkpointer=checkpointer)
