"""Agent tools: schemas sent to Claude and their (validated) executors.

Outbound actions are split into two steps so the model can never send a
message on its own:
  1. `propose_email` / `propose_telegram` only validate and store a
     `pending_action` in graph state.
  2. The `confirm_action` graph node executes it after an explicit "yes" from
     the customer (spoken or clicked), then the integration layer re-checks
     allow-lists and rate limits before anything leaves the server.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal, Protocol

from email_validator import EmailNotValidError, validate_email
from pydantic import BaseModel, Field, ValidationError, field_validator

from app.agents.knowledge import cancellation_check, lookup_order, normalize_order_id
from app.core.logging import log_event

logger = logging.getLogger(__name__)


def _nullable(schema: dict[str, Any]) -> dict[str, Any]:
    return {**schema, "type": [schema["type"], "null"]}


def _tool(name: str, description: str, properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "strict": True,
        "eager_input_streaming": True,
        "input_schema": {
            "type": "object",
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        },
    }


# Tool order is fixed: the tool list is part of the cached prompt prefix.
TOOL_DEFINITIONS: list[dict[str, Any]] = [
    _tool(
        "lookup_order",
        "Get the status of an order by number (NV-12345).",
        {"order_id": {"type": "string"}},
    ),
    _tool(
        "save_customer_info",
        "Remember customer details from the conversation; null for anything not mentioned.",
        {
            "name": _nullable({"type": "string"}),
            "email": _nullable({"type": "string"}),
            "phone": _nullable({"type": "string"}),
            "order_id": _nullable({"type": "string"}),
            "issue_summary": _nullable({"type": "string"}),
        },
    ),
    _tool(
        "propose_email",
        "Prepare (not send) an email to the customer; the customer confirms before sending.",
        {
            "to": {"type": "string"},
            "subject": {"type": "string"},
            "body": {"type": "string"},
            "kind": {
                "type": "string",
                "enum": ["confirmation", "notification", "summary", "other"],
            },
        },
    ),
    _tool(
        "propose_telegram",
        "Prepare (not send) a Telegram message to the customer; the customer confirms first.",
        {
            "message": {"type": "string"},
            "kind": {"type": "string", "enum": ["update", "notification", "summary", "other"]},
        },
    ),
    _tool(
        "propose_order_cancellation",
        "Prepare (not perform) cancelling an order; the customer confirms before it happens.",
        {"order_id": {"type": "string"}},
    ),
    _tool(
        "escalate_to_human",
        "Hand the case to a human representative.",
        {
            "reason": {"type": "string"},
            "summary": {"type": "string"},
            "priority": {"type": "string", "enum": ["low", "normal", "high"]},
        },
    ),
]
TOOL_NAMES = frozenset(t["name"] for t in TOOL_DEFINITIONS)


# --- Input models (the SDK's tolerant parser can return partial input) ---


class LookupOrderInput(BaseModel):
    order_id: str = Field(min_length=1, max_length=40)


class SaveCustomerInfoInput(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=30)
    order_id: str | None = Field(default=None, max_length=40)
    issue_summary: str | None = Field(default=None, max_length=300)


class ProposeEmailInput(BaseModel):
    to: str = Field(max_length=254)
    subject: str = Field(min_length=1, max_length=150)
    body: str = Field(min_length=1, max_length=4000)
    kind: Literal["confirmation", "notification", "summary", "other"]

    @field_validator("to")
    @classmethod
    def _valid_address(cls, value: str) -> str:
        return validate_email_address(value)


class ProposeTelegramInput(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    kind: Literal["update", "notification", "summary", "other"]


class EscalateInput(BaseModel):
    reason: str = Field(min_length=1, max_length=300)
    summary: str = Field(min_length=1, max_length=1500)
    priority: Literal["low", "normal", "high"]


def validate_email_address(address: str) -> str:
    """Syntax-validate and normalise an address (no network lookup on the hot path)."""
    try:
        return validate_email(address.strip(), check_deliverability=False).normalized
    except EmailNotValidError as exc:
        raise ValueError(f"invalid email address: {exc}") from exc


# --- Execution ---


class EscalationSink(Protocol):
    async def create_escalation(self, conversation_id: str, ticket: dict[str, Any]) -> None: ...


@dataclass
class ToolOutcome:
    content: str | dict[str, Any]
    is_error: bool = False
    profile_update: dict[str, Any] | None = None
    pending_action: dict[str, Any] | None = None
    escalation: dict[str, Any] | None = None


def _error(message: str) -> ToolOutcome:
    return ToolOutcome({"error": message}, is_error=True)


async def run_tool(
    name: str,
    raw_input: Any,
    *,
    conversation_id: str,
    profile: dict[str, Any],
    escalations: EscalationSink | None = None,
) -> ToolOutcome:
    if name not in TOOL_NAMES:
        return _error(f"unknown tool {name}")
    if not isinstance(raw_input, dict):
        return _error("INVALID_JSON: tool input must be an object")
    try:
        if name == "lookup_order":
            args = LookupOrderInput.model_validate(raw_input)
            result = lookup_order(args.order_id)
            update = {"order_id": result["order_id"]} if result.get("found") else None
            return ToolOutcome(result, profile_update=update)

        if name == "save_customer_info":
            args = SaveCustomerInfoInput.model_validate(raw_input)
            update = {k: v for k, v in args.model_dump().items() if v}
            if "email" in update:
                try:
                    update["email"] = validate_email_address(update["email"])
                except ValueError:
                    update.pop("email")
                    return ToolOutcome(
                        {
                            "saved": {**profile, **update},
                            "warning": "email looks invalid; ask the customer to spell it again",
                        },
                        profile_update=update,
                    )
            if "order_id" in update:
                update["order_id"] = normalize_order_id(update["order_id"]) or update["order_id"]
            return ToolOutcome({"saved": {**profile, **update}}, profile_update=update)

        if name == "propose_email":
            args = ProposeEmailInput.model_validate(raw_input)
            action = _pending("email", args.model_dump())
            return ToolOutcome(
                {
                    "status": "awaiting_customer_confirmation",
                    "action_id": action["id"],
                    "instruction": "Ask the customer to confirm sending to this address.",
                },
                pending_action=action,
                profile_update={"email": args.to},
            )

        if name == "propose_telegram":
            args = ProposeTelegramInput.model_validate(raw_input)
            action = _pending("telegram", args.model_dump())
            return ToolOutcome(
                {
                    "status": "awaiting_customer_confirmation",
                    "action_id": action["id"],
                    "instruction": "Ask the customer to confirm sending this Telegram message.",
                },
                pending_action=action,
            )

        if name == "propose_order_cancellation":
            args = LookupOrderInput.model_validate(raw_input)
            check = cancellation_check(args.order_id)
            if not check["cancellable"]:
                return ToolOutcome(
                    {
                        **check,
                        "instruction": "Explain why it cannot be cancelled now and what the "
                        "customer can do instead.",
                    }
                )
            action = _pending("cancel_order", {"order_id": check["order_id"]})
            return ToolOutcome(
                {
                    "status": "awaiting_customer_confirmation",
                    "action_id": action["id"],
                    "order_id": check["order_id"],
                    "instruction": "Ask the customer to confirm the cancellation. Do not say it "
                    "is cancelled until the system confirms.",
                },
                pending_action=action,
                profile_update={"order_id": check["order_id"]},
            )

        if name == "escalate_to_human":
            args = EscalateInput.model_validate(raw_input)
            ticket = {
                "ticket_id": f"ESC-{uuid.uuid4().hex[:8].upper()}",
                "created_at": datetime.now(UTC).isoformat(),
                **args.model_dump(),
                "customer": {k: v for k, v in profile.items() if k in ("name", "order_id")},
            }
            if escalations is not None:
                await escalations.create_escalation(conversation_id, ticket)
            log_event(
                logger,
                "escalation_created",
                ticket_id=ticket["ticket_id"],
                priority=args.priority,
                conversation_id=conversation_id,
            )
            return ToolOutcome(
                {
                    "status": "escalated",
                    "ticket_id": ticket["ticket_id"],
                    "instruction": "Tell the customer a human representative will contact them; "
                    "do not promise a specific time.",
                },
                escalation=ticket,
            )
    except ValidationError as exc:
        fields = ", ".join(".".join(map(str, e["loc"])) + f": {e['msg']}" for e in exc.errors())
        return _error(f"invalid input ({fields})")
    return _error("unhandled tool")  # pragma: no cover


def _pending(kind: str, payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": f"act_{uuid.uuid4().hex[:12]}",
        "kind": kind,
        "payload": payload,
        "created_at": datetime.now(UTC).isoformat(),
    }
