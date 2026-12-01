"""Pronunciation lexicon: how words are *spelled for the voice engine*.

The TTS receives Arabic without vowel marks and guesses pronunciation, often the
formal (MSA) one: «أقدر» with a hard ق instead of Egyptian «أَأْدَر». Each entry
maps a written word to an Egyptian spelling with vowel marks. It is applied only to
the text sent to TTS; the chat shows the normal spelling.

Every entry must be confirmed by listening (see docs/evaluation.md §8). Add
words only after a human has compared the audio.
"""

from __future__ import annotations

import re

# written form → spelling for the voice. Confirmed by a native listener:
# version 3 ("Egyptian spelling") was judged closest (2026-12-01).
LEXICON: dict[str, str] = {
    "أقدر": "أَأْدَر",
    "اقدر": "أَأْدَر",
    "أساعدك": "أَساعْدَك",
    "اساعدك": "أَساعْدَك",
    "إزاي": "إِزَّاي",
    "ازاي": "إِزَّاي",
    "النهارده": "النَّهارْدَه",
    "النهاردة": "النَّهارْدَه",
}

# Whole words, optionally preceded by the conjunction و / ف (e.g. «وأقدر»).
_PATTERN = re.compile(
    r"(?<![\wً-ْ])([وف]?)("
    + "|".join(sorted(map(re.escape, LEXICON), key=len, reverse=True))
    + r")(?![\wً-ْ])"
)


def apply_lexicon(text: str) -> str:
    return _PATTERN.sub(lambda m: m.group(1) + LEXICON[m.group(2)], text)
