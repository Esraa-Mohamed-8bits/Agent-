"""Structured logging with redaction of secrets and customer PII.

Every log record passes through `RedactingFilter` before it is formatted, so
an email address, phone number or API key that reaches a log message
(including exception text) is masked.
"""

from __future__ import annotations

import json
import logging
import re
import sys
from datetime import UTC, datetime
from typing import Any

_EMAIL_RE = re.compile(r"([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")
_PHONE_RE = re.compile(r"(?<!\w)(\+?\d[\d\s-]{7,}\d)(?!\w)")
_BEARER_RE = re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9._~+/=-]{8,}")
_SECRET_RE = re.compile(
    r"\b(sk-[A-Za-z0-9_-]{8,}|gsk_[A-Za-z0-9]{8,}|xi-[A-Za-z0-9]{8,}|\d{6,12}:[A-Za-z0-9_-]{30,})"
)
_KV_SECRET_RE = re.compile(
    r"(?i)\b(api[_-]?key|token|password|secret|authorization)(\"?\s*[:=]\s*\"?)([^\s\",}]+)"
)


_ORG_ID_RE = re.compile(r"\borg_[A-Za-z0-9]{8,}")


def redact_secrets(text: str) -> str:
    """Mask credentials and account identifiers (API keys, bearer tokens, org IDs)."""
    text = _ORG_ID_RE.sub("org_***", text)
    text = _BEARER_RE.sub(r"\1 ***", text)
    text = _SECRET_RE.sub("***", text)
    return _KV_SECRET_RE.sub(r"\1\2***", text)


def redact(text: str) -> str:
    """Mask credentials and personal data (emails, phone numbers) in free text."""
    text = redact_secrets(text)
    text = _EMAIL_RE.sub(r"\1***@\2", text)
    text = _PHONE_RE.sub(lambda m: "***" + re.sub(r"\D", "", m.group(1))[-2:], text)
    return text


def _redact_value(value: Any) -> Any:
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {k: _redact_value(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_redact_value(v) for v in value]
    return value


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(record.getMessage())
        record.args = ()
        extra = getattr(record, "extra_fields", None)
        if isinstance(extra, dict):
            record.extra_fields = _redact_value(extra)
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        extra = getattr(record, "extra_fields", None)
        if isinstance(extra, dict):
            payload.update(extra)
        if record.exc_info:
            payload["exc"] = redact(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: str = "INFO", json_output: bool = True) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.addFilter(RedactingFilter())
    handler.setFormatter(
        JsonFormatter()
        if json_output
        else logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    )
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    for noisy in ("httpx", "httpcore"):
        logging.getLogger(noisy).setLevel("WARNING")


def log_event(logger: logging.Logger, msg: str, level: int = logging.INFO, **fields: Any) -> None:
    """Log a message with structured fields (redacted by the filter)."""
    logger.log(level, msg, extra={"extra_fields": fields})
