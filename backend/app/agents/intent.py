"""Fast rule-based intent classification (sub-millisecond, no LLM call).

This layer handles routing that must be deterministic, chiefly yes/no answers
to a pending email/Telegram confirmation, and labels each turn for analytics.
Open-ended understanding is left to the LLM's tool selection in the same call
that writes the answer (see docs/architecture.md §2).
"""

from __future__ import annotations

from enum import StrEnum

from app.utils.arabic import normalize_for_matching


class Intent(StrEnum):
    CONFIRM_YES = "confirm_yes"
    CONFIRM_NO = "confirm_no"
    GREETING = "greeting"
    GOODBYE = "goodbye"
    HUMAN_AGENT = "human_agent_request"
    COMPLAINT = "complaint"
    ORDER_STATUS = "order_status"
    CANCEL_ORDER = "cancel_order"
    RETURN_REFUND = "return_refund"
    SHIPPING = "shipping"
    PAYMENT = "payment"
    WARRANTY = "warranty"
    SEND_EMAIL = "send_email"
    SEND_TELEGRAM = "send_telegram"
    OTHER = "other"


# Phrases are written in normalised form (see app.utils.arabic.normalize_for_matching).
_YES = (
    "ايوه",
    "ايوا",
    "اه",
    "نعم",
    "تمام",
    "ماشي",
    "اكيد",
    "موافق",
    "ابعت",
    "ابعته",
    "ابعتها",
    "اتفضل ابعت",
    "يلا",
    "طبعا",
    "صح",
    "اوكي",
    "اوك",
    "ok",
    "okay",
    "yes",
    "sure",
    "send it",
)
_NO = (
    "لا",
    "لاء",
    "لأ",
    "مش عايز",
    "متبعتش",
    "ماتبعتش",
    "بلاش",
    "الغي",
    "الغيه",
    "استني",
    "لا شكرا",
    "مش دلوقتي",
    "no",
    "cancel",
    "dont send",
    "don't send",
    "stop",
)
_KEYWORDS: list[tuple[Intent, tuple[str, ...]]] = [
    (
        Intent.HUMAN_AGENT,
        (
            "موظف",
            "حد بشري",
            "انسان",
            "اكلم حد",
            "مدير",
            "خدمه عملاء بشري",
            "human",
            "agent",
            "representative",
        ),
    ),
    (
        Intent.COMPLAINT,
        (
            "شكوي",
            "اشتكي",
            "زعلان",
            "سييء",
            "سيئ",
            "مستفز",
            "مهزله",
            "نصب",
            "حرام عليكم",
            "مش مقبول",
            "complaint",
        ),
    ),
    (Intent.SEND_EMAIL, ("ايميل", "الايميل", "بريد", "email", "e-mail", "mail")),
    (Intent.SEND_TELEGRAM, ("تليجرام", "تلجرام", "telegram")),
    (
        Intent.CANCEL_ORDER,
        (
            "الغي الطلب",
            "الغاء الطلب",
            "الغي الاوردر",
            "الغاء الاوردر",
            "cancel my order",
            "cancel the order",
        ),
    ),
    (
        Intent.RETURN_REFUND,
        ("ارجع", "استرجاع", "مرتجع", "استبدال", "ابدل", "فلوسي", "refund", "return"),
    ),
    (
        Intent.ORDER_STATUS,
        ("الطلب", "طلبي", "الاوردر", "اوردر", "الشحنه", "وصل", "اتاخر", "متابعه", "nv", "order"),
    ),
    (Intent.SHIPPING, ("شحن", "توصيل", "مندوب", "shipping", "delivery")),
    (
        Intent.PAYMENT,
        (
            "دفع",
            "ادفع",
            "فيزا",
            "كاش",
            "تقسيط",
            "قسط",
            "انستاباي",
            "محفظه",
            "payment",
            "installment",
        ),
    ),
    (Intent.WARRANTY, ("ضمان", "عطل", "عطلان", "باظ", "عيب", "بايظ", "warranty", "broken")),
    (
        Intent.GREETING,
        ("السلام عليكم", "اهلا", "مرحبا", "صباح الخير", "مساء الخير", "ازيك", "hello", "hi"),
    ),
    (Intent.GOODBYE, ("مع السلامه", "سلام", "باي", "شكرا", "متشكر", "bye", "thanks", "thank you")),
]


# Attached Arabic clitics (conjunction/preposition + article), longest first.
_PREFIXES = ("وال", "بال", "فال", "كال", "لل", "ال", "و", "ب", "ل", "ف")


def _variants(token: str) -> set[str]:
    """A token plus its forms with leading clitics removed ("والشحن" -> "شحن")."""
    forms = {token}
    for prefix in _PREFIXES:
        if token.startswith(prefix) and len(token) - len(prefix) >= 2:
            forms.add(token[len(prefix) :])
    return forms


def _contains(text: str, phrase: str) -> bool:
    """Whole-phrase containment on normalised text, tolerant of attached clitics."""
    if " " in phrase:
        return f" {phrase} " in f" {text} "
    phrase_forms = _variants(phrase)
    return any(_variants(token) & phrase_forms for token in text.split())


# Words that mean "cancel": a refusal when the pending action is a message
# ("cancel, don't send it"), but consent when the pending action IS a cancellation.
_CANCEL_WORDS = frozenset({"الغي", "الغيه", "الغيها", "cancel"})
_CANCEL_YES_EXTRA = ("الغي", "الغيه", "الغيها", "اه الغيه", "cancel", "cancel it")


def classify_confirmation(text: str, action_kind: str | None = None) -> Intent | None:
    """Return CONFIRM_YES / CONFIRM_NO for short replies to a confirmation question."""
    norm = normalize_for_matching(text)
    if not norm or len(norm.split()) > 8:
        return None
    no_words = _NO
    yes_words = _YES
    if action_kind == "cancel_order":
        no_words = tuple(w for w in _NO if normalize_for_matching(w) not in _CANCEL_WORDS)
        yes_words = _YES + _CANCEL_YES_EXTRA
    # "No" is checked first: "لا، ابعت بعدين" should never be read as consent.
    if any(_contains(norm, normalize_for_matching(phrase)) for phrase in no_words):
        return Intent.CONFIRM_NO
    if any(_contains(norm, normalize_for_matching(phrase)) for phrase in yes_words):
        return Intent.CONFIRM_YES
    return None


def classify_intent(text: str) -> Intent:
    norm = normalize_for_matching(text)
    if not norm:
        return Intent.OTHER
    for intent, phrases in _KEYWORDS:
        if any(_contains(norm, normalize_for_matching(p)) for p in phrases):
            return intent
    return Intent.OTHER
