"""Arabic text processing used on STT output and for evaluation (WER).

Two levels of normalisation:
* `clean_transcript` keeps the text readable. It is shown to the user and sent to the LLM.
* `normalize_for_matching` folds orthographic variants and is used for intent
  rules and WER computation. Whisper and human transcribers disagree on
  alef/hamza forms, taa marbuta and yaa/alef-maqsura, especially in
  Egyptian Arabic.
"""

from __future__ import annotations

import re
import unicodedata

_DIACRITICS_RE = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭ]")
_TATWEEL = "ـ"
_ALEF_VARIANTS_RE = re.compile("[آأإٱ]")  # آ أ إ ٱ -> ا
_ARABIC_PUNCT_RE = re.compile(r"[،؛؟٪-٭۔.,!?;:\"'()\[\]{}«»…\-–—]")
_WHITESPACE_RE = re.compile(r"\s+")
_ARABIC_CHAR_RE = re.compile(r"[؀-ۿ]")
_LATIN_CHAR_RE = re.compile(r"[A-Za-z]")
_EASTERN_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

# Common Egyptian-dialect markers (normalised spelling). Used only as a
# lightweight hint for response style; never as a hard classifier.
_EGYPTIAN_MARKERS = frozenset(
    {
        "عايز",
        "عايزه",
        "عاوز",
        "عاوزه",
        "ازاي",
        "ازيك",
        "دلوقتي",
        "كده",
        "ليه",
        "فين",
        "امتي",
        "مش",
        "بتاع",
        "بتاعي",
        "بتاعتي",
        "اوي",
        "خالص",
        "ماشي",
        "طب",
        "ايوه",
        "اه",
        "لسه",
        "عشان",
        "علشان",
        "يعني",
        "بقي",
        "النهارده",
        "بكره",
        "حاجه",
        "مفيش",
        "معلش",
        "اللي",
        "ده",
        "دي",
        "دول",
        "ايه",
        "اتاخر",
        "بيقول",
    }
)
_MSA_MARKERS = frozenset(
    {
        "اريد",
        "ماذا",
        "لماذا",
        "كيف",
        "متي",
        "هذا",
        "هذه",
        "الذي",
        "التي",
        "ليس",
        "لدي",
        "لقد",
        "سوف",
        "لكن",
        "ايضا",
        "حيث",
        "الان",
        "هل",
        "يمكنني",
        "اود",
    }
)


def clean_transcript(text: str) -> str:
    """Light cleanup that preserves meaning and readability."""
    text = unicodedata.normalize("NFKC", text)
    text = text.replace(_TATWEEL, "")
    text = _WHITESPACE_RE.sub(" ", text)
    return text.strip()


def normalize_for_matching(text: str) -> str:
    """Aggressive orthographic folding for matching and WER."""
    text = clean_transcript(text).lower()
    text = _DIACRITICS_RE.sub("", text)
    text = _ALEF_VARIANTS_RE.sub("ا", text)
    text = text.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    text = text.translate(_EASTERN_DIGITS)
    text = _ARABIC_PUNCT_RE.sub(" ", text)
    return _WHITESPACE_RE.sub(" ", text).strip()


def tokenize(text: str) -> list[str]:
    normalized = normalize_for_matching(text)
    return normalized.split() if normalized else []


def detect_dialect(text: str) -> str:
    """Heuristic dialect hint: 'egyptian', 'msa', 'english' or 'unknown'."""
    if not _ARABIC_CHAR_RE.search(text):
        return "english" if _LATIN_CHAR_RE.search(text) else "unknown"
    tokens = tokenize(text)
    egyptian = sum(
        1 for t in tokens if t in _EGYPTIAN_MARKERS or t.removeprefix("و") in _EGYPTIAN_MARKERS
    )
    msa = sum(1 for t in tokens if t in _MSA_MARKERS or t.removeprefix("و") in _MSA_MARKERS)
    if egyptian > msa:
        return "egyptian"
    if msa > egyptian:
        return "msa"
    return "unknown"


def word_error_rate(reference: str, hypothesis: str) -> float:
    """WER = (S + D + I) / N on normalised tokens (Levenshtein over words)."""
    ref, hyp = tokenize(reference), tokenize(hypothesis)
    if not ref:
        return 0.0 if not hyp else 1.0
    previous = list(range(len(hyp) + 1))
    for i, ref_word in enumerate(ref, start=1):
        current = [i] + [0] * len(hyp)
        for j, hyp_word in enumerate(hyp, start=1):
            cost = 0 if ref_word == hyp_word else 1
            current[j] = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + cost)
        previous = current
    return previous[-1] / len(ref)


_DIGIT_WORDS = {
    "صفر": "0",
    "زيرو": "0",
    "واحد": "1",
    "الواحد": "1",
    "اتنين": "2",
    "اثنين": "2",
    "اثنان": "2",
    "إثنين": "2",
    "إثنان": "2",
    "تلاته": "3",
    "تلاتة": "3",
    "ثلاث": "3",
    "ثلاثه": "3",
    "ثلاثة": "3",
    "اربعه": "4",
    "أربعة": "4",
    "اربعة": "4",
    "أربع": "4",
    "خمسه": "5",
    "خمسة": "5",
    "خمس": "5",
    "سته": "6",
    "ستة": "6",
    "ست": "6",
    "سبعه": "7",
    "سبعة": "7",
    "سبع": "7",
    "تمانيه": "8",
    "تمانية": "8",
    "ثمانية": "8",
    "ثماني": "8",
    "تسعه": "9",
    "تسعة": "9",
    "تسع": "9",
}
_EASTERN = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
# "إن في" / "ان في" / "NV" (Whisper's rendering of the spoken letters), optional "شرطة",
# then digits or digit words separated by spaces, dashes or commas.
_SPOKEN_ID_RE = re.compile(
    r"(?:\b[إأا]ن\s*في\b|\bNV\b|\bN\s*V\b|\b[إأ]ن\s*ڤي\b|\S*في\s+(?=شرط[ةه]))"
    r"[\s،,\-]*(?:شرط[ةه][\s،,\-]*)?(?:الـ?\s*)?"
    r"((?:(?:\d|[\u0660-\u0669]|"
    + "|".join(sorted(map(re.escape, _DIGIT_WORDS), key=len, reverse=True))
    + r")[\s،,.\-]*){5,12})",
    re.IGNORECASE,
)


def normalize_spoken_order_ids(text: str) -> str:
    """Rewrite spoken/garbled order numbers (e.g. «أن في شرطة الواحد صفر اتنين تلاتة أربعة»)
    as canonical NV-10234. Only rewrites when exactly five digits are recovered."""

    def fix(match: re.Match[str]) -> str:
        tokens = re.findall(r"\d|[\u0660-\u0669]|[^\s،,.\-\d]+", match.group(1))
        digits = "".join(_DIGIT_WORDS.get(t, t.translate(_EASTERN)) for t in tokens)
        if len(digits) == 5 and digits.isdigit():
            trailing = match.group(0)[len(match.group(0).rstrip(" ،,.-")) :]
            return f"NV-{digits}{trailing}"
        return match.group(0)

    return _SPOKEN_ID_RE.sub(fix, text)
