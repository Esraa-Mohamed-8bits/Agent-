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

# written form → spelling for the voice. Confirmed by a native listener (2026-12-01):
# variant "B" (Egyptian vowels, ق → ء, no case endings) judged best for both voices,
# over the plain spelling, MSA vowel marks, and the same spelling spoken slower.
LEXICON: dict[str, str] = {
    "أقدر": "أَأْدَرْ",
    "اقدر": "أَأْدَرْ",
    "أساعدك": "أَسَاعْدَكْ",
    "اساعدك": "أَسَاعْدَكْ",
    "إزاي": "إِزَّايْ",
    "ازاي": "إِزَّايْ",
    "النهارده": "إِنَّهَارْدَهْ",
    "النهاردة": "إِنَّهَارْدَهْ",
    # Batch 2, confirmed in context (2026-12-01): the Egyptian respelling was judged
    # better in all four test sentences.
    "تقدر": "تِأْدَرْ",
    "تدفع": "تِدْفَعْ",
    "كاش": "كَاشْ",
    "عند": "عَنْدْ",
    "الاستلام": "الاِسْتِلَامْ",
    "طلبك": "طَلَبَكْ",
    "اتشحن": "اِتْشَحَنْ",
    "بياخد": "بِيَاخُدْ",
    "يومين": "يُومِينْ",
    "عايز": "عَايِزْ",
    "حاجة": "حَاجَةْ",
    "حاجه": "حَاجَةْ",
    "تانية": "تَانْيَةْ",
    "تانيه": "تَانْيَةْ",
    "دلوقتي": "دِلْوَأْتِي",
    "دلوقت": "دِلْوَأْتِي",
    "الشحن": "الشَّحْنْ",
    "مجاني": "مَجَّانِي",
    "لو": "لَوْ",
    "الطلب": "الطَّلَبْ",
    "أكتر": "أَكْتَرْ",
    "اكتر": "أَكْتَرْ",
    "من": "مِنْ",
    # Egyptian links the two words («talat-t-alaf»); «آلاف» alone is not respelled.
    "تلات آلاف": "تَلَاتْ تُلَافْ",
    "تلات": "تَلَاتْ",
}

# Whole words, optionally preceded by the conjunction و / ف (e.g. «وأقدر»).
_PATTERN = re.compile(
    r"(?<![\wً-ْ])([وف]?)("
    + "|".join(sorted(map(re.escape, LEXICON), key=len, reverse=True))
    + r")(?![\wً-ْ])"
)


def apply_lexicon(text: str) -> str:
    return _PATTERN.sub(lambda m: m.group(1) + LEXICON[m.group(2)], text)
