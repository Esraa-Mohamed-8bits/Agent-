"""Deterministic response validation (no extra LLM call on the hot path)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.core.logging import redact_secrets
from app.utils.arabic import normalize_for_matching
from app.utils.text_chunker import sanitize_for_speech

FALLBACK_REPLY = "عذرًا، مش قادرة أجاوب على ده دلوقتي. تحب أحولك لموظف من خدمة العملاء؟"
MAX_SPOKEN_CHARS = 900

# Promises the agent must never make on its own (see the system prompt).
_UNSUPPORTED_PROMISE_RE = re.compile(
    r"(هنعوضك|هتاخد تعويض|هنديك خصم|خصم خاص ليك|هنرجعلك الفلوس فورا|we will compensate)",
    re.IGNORECASE,
)
_PROMPT_LEAK_RE = re.compile(r"(system prompt|التعليمات دي|escalate_to_human|propose_email)", re.I)


@dataclass
class ValidationResult:
    text: str
    issues: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.issues


def validate_response(text: str) -> ValidationResult:
    issues: list[str] = []
    cleaned = sanitize_for_speech(text).strip()
    if not cleaned:
        return ValidationResult(FALLBACK_REPLY, ["empty_response"])
    redacted = redact_secrets(cleaned)
    if redacted != cleaned:
        issues.append("sensitive_data_redacted")
        cleaned = redacted
    if len(cleaned) > MAX_SPOKEN_CHARS:
        issues.append("too_long_for_voice")
    if _UNSUPPORTED_PROMISE_RE.search(cleaned):
        issues.append("unsupported_promise")
    if _PROMPT_LEAK_RE.search(cleaned):
        issues.append("internal_detail_leak")
    return ValidationResult(cleaned, issues)


# "I transferred / will transfer you to an employee/specialist/human" in EG and MSA.
_ESCALATION_CLAIM_RE = re.compile(
    r"(حولت|هحول|هحولك|حولتك|حولنا|هنحول|سيتم تحويل|تم تحويل|سأحول|ساحول|حوّلت|هحوّل)"
    r".{0,40}(موظف|مختص|متخصص|فريق|المسؤول|بشري|الدعم)"
)


def claims_escalation(text: str) -> bool:
    return bool(_ESCALATION_CLAIM_RE.search(normalize_for_matching(text)))
