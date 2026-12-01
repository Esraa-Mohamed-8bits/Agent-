"""Split a streaming LLM token stream into speakable clauses for TTS.

The first clause is released as early as possible to minimise time-to-first-
audio. Later clauses are allowed to be longer, which gives the TTS engine
better prosody.
"""

from __future__ import annotations

import re

# Strong boundaries end a sentence; weak boundaries end a clause.
_STRONG = set(".!?؟…\n")
_WEAK = set("،,;؛:")
_MARKDOWN_RE = re.compile(r"[*_#`>|~]+|\[(.*?)\]\(.*?\)")
_SPACES_RE = re.compile(r"[ \t]+")


_INVISIBLE_RE = re.compile("[\u200b-\u200f\u2028-\u202e\u2060-\u2064\ufeff]")
_ORDER_ID_SPEECH_RE = re.compile(r"\bNV[\s\-‐-―_]*(\d{5})\b", re.IGNORECASE)


def strip_invisible(text: str) -> str:
    """Zero-width and bidi control characters (seen in a fallback model's output)."""
    return _INVISIBLE_RE.sub("", text)


def speakable(text: str) -> str:
    """Text as it should be *spoken*: order numbers read letter-by-letter and digit-by-digit.

    Measured: the TTS read "NV-10234" as "إن في شرطة عشرة آلاف…" (the hyphen as
    "شرطة"). Digit-by-digit is also what customers repeat back most reliably.
    """
    from app.speech.pronunciation import apply_lexicon

    text = _ORDER_ID_SPEECH_RE.sub(lambda m: "إن في، " + " ".join(m.group(1)) + "،", text)
    return apply_lexicon(text)


def sanitize_for_speech(text: str) -> str:
    """Remove markdown artefacts and emojis that TTS would read aloud or mispronounce."""
    text = strip_invisible(text)
    text = _MARKDOWN_RE.sub(lambda m: m.group(1) or " ", text)
    text = "".join(
        ch for ch in text if not (0x1F300 <= ord(ch) <= 0x1FAFF or 0x2600 <= ord(ch) <= 0x27BF)
    )
    return _SPACES_RE.sub(" ", text)


class ClauseChunker:
    def __init__(
        self,
        first_min_chars: int = 6,
        min_chars: int = 40,
        max_chars: int = 220,
    ) -> None:
        self._buffer = ""
        self._emitted = 0
        self.first_min_chars = first_min_chars
        self.min_chars = min_chars
        self.max_chars = max_chars

    def _threshold(self) -> int:
        return self.first_min_chars if self._emitted == 0 else self.min_chars

    def feed(self, delta: str) -> list[str]:
        """Add streamed text; return any clauses that are ready to synthesise."""
        self._buffer += delta
        ready: list[str] = []
        while True:
            clause = self._take_clause()
            if clause is None:
                break
            ready.append(clause)
        return ready

    def flush(self) -> list[str]:
        rest = sanitize_for_speech(self._buffer).strip()
        self._buffer = ""
        if rest:
            self._emitted += 1
            return [rest]
        return []

    def _take_clause(self) -> str | None:
        buf = self._buffer
        threshold = self._threshold()
        cut = None
        for index, char in enumerate(buf):
            # A boundary only counts once the following char shows it is final
            # (e.g. "3.5" or "..." must not split mid-token).
            if index + 1 >= len(buf):
                break
            nxt = buf[index + 1]
            if char in _STRONG and (nxt.isspace() or nxt in _STRONG) and index + 1 >= threshold:
                cut = index + 1
                break
            # Commas split only the first clause (fast start). Later, each separately
            # synthesised piece resets intonation, so whole sentences sound smoother.
            if self._emitted == 0 and char in _WEAK and nxt.isspace() and index + 1 >= threshold:
                cut = index + 1
                break
        if cut is None and len(buf) >= self.max_chars:
            space = buf.rfind(" ", 0, self.max_chars)
            cut = space if space > threshold else self.max_chars
        if cut is None:
            return None
        clause = sanitize_for_speech(buf[:cut]).strip()
        self._buffer = buf[cut:].lstrip()
        if not clause:
            return None
        self._emitted += 1
        return clause
