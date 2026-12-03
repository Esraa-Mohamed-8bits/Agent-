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
    # Batch 3, confirmed in context (2026-12-01): respelling better in all four sentences.
    # «ثانية» alone also means "second (ordinal)", so only the confirmed phrase changes.
    "ثانية أشوفلك": "سَانْيَةْ أَشُوفْلَكْ",
    "أشوفلك": "أَشُوفْلَكْ",
    "اشوفلك": "أَشُوفْلَكْ",
    "ممكن": "مُمْكِنْ",
    "تقولي": "تِأُولِّي",
    "رقم": "رَأَمْ",
    "آسفة": "آسْفَةْ",
    "آسفه": "آسْفَةْ",
    "اسفة": "آسْفَةْ",
    "جدًا": "جِدًّا",
    "جداً": "جِدًّا",
    "جدا": "جِدًّا",
    "على": "عَلَى",
    "اللي": "اِللِّي",
    "حصل": "حَصَلْ",
    "هحولك": "هَحَوِّلَكْ",
    "لموظف": "لِمُوَظَّفْ",
    "مختص": "مُخْتَصْ",
    "هيتواصل": "هَيِتْوَاصِلْ",
    "وهيتواصل": "وِهَيِتْوَاصِلْ",
    "معاك": "مَعَاكْ",
    "تحب": "تِحِبْ",
    "أبعتلك": "أَبْعَتْلَكْ",
    "ابعتلك": "أَبْعَتْلَكْ",
    "ملخص": "مُلَخَّصْ",
    "المكالمة": "المُكَالْمَةْ",
    "المكالمه": "المُكَالْمَةْ",
    "الإيميل": "الإِيمِيلْ",
    "الايميل": "الإِيمِيلْ",
    # Batch 4, confirmed in context (2026-12-01): respelling better in all four sentences.
    # Context-dependent readings are phrase entries only: «ترجع» alone can also be
    # «تِرْجَع» (comes back), «قيد» outside this phrase is formal.
    "لسه": "لِسَّهْ",
    "قيد التجهيز": "أَيْدِ التَّجْهِيزْ",
    "التجهيز": "التَّجْهِيزْ",
    "وتقدر": "وِتِأْدَرْ",
    "تلغيه": "تِلْغِيهْ",
    "مجانًا": "مَجَّانًا",
    "مجاناً": "مَجَّانًا",
    "مجانا": "مَجَّانًا",
    "ترجع المنتج": "تِرَجَّعْ المُنْتَجْ",
    "المنتج": "المُنْتَجْ",
    "خلال": "خِلَالْ",
    "14": "أَرْبَعْتَاشَرْ",  # the only number confirmed by ear so far
    "يوم": "يُومْ",
    "العلبة": "العِلْبَةْ",
    "العلبه": "العِلْبَةْ",
    "مقفولة": "مَأْفُولَةْ",
    "مقفوله": "مَأْفُولَةْ",
    "كل": "كُلّْ",
    "المنتجات": "المُنْتَجَاتْ",
    "عليها": "عَلِيهَا",
    "ضمان": "ضَمَانْ",
    "سنة": "سَنَةْ",
    "الإكسسوارات": "الإِكْسِسْوَارَاتْ",
    "والإكسسوارات": "وِالإِكْسِسْوَارَاتْ",
    "ستة": "سِتَّةْ",
    "شهور": "شُهُورْ",
    "الفلوس": "الفِلُوسْ",
    "بترجع": "بِتِرْجَعْ",
    "بنفس": "بِنَفْسْ",
    "طريقة": "طَرِيأَةْ",
    "الدفع": "الدَّفْعْ",
    # Linked like «تلات تلاف»: «saba' tiyyam».
    "سبع أيام": "سَبَعْ تِيَّامْ",
    "سبع": "سَبَعْ",
    "عمل": "عَمَلْ",
    # App name, confirmed by ear in both voices (2026-12-01): unvowelled «سيرا» was
    # read with tanween on the final alef («سيرًا»).
    "سيرا": "سِيرَا",
    # Batch 5, confirmed in context (2026-12-03): the most frequent words in real replies
    # that the lexicon did not cover; the respelling was judged better in all five sentences.
    "تمام": "تَمَامْ",
    "عشان": "عَشَانْ",
    "أجهزلك": "أَجَهِّزْلَكْ",
    "اجهزلك": "أَجَهِّزْلَكْ",
    "محتاجة": "مِحْتَاجَةْ",
    "محتاجه": "مِحْتَاجَةْ",
    "محتاج": "مِحْتَاجْ",
    "وإيميلك": "وِإِيمِيلَكْ",
    "إيميلك": "إِيمِيلَكْ",
    "ايميلك": "إِيمِيلَكْ",
    "الضمان": "الضَّمَانْ",
    "اللابتوب": "اللَّابْتُوبْ",
    "كاملة": "كَامْلَةْ",
    "كامله": "كَامْلَةْ",
    "تاريخ": "تَارِيخْ",
    "الشراء": "الشِّرَا",
    # Construct form «khedmet el-'omala»; «خدمة» alone is not respelled.
    "خدمة العملاء": "خِدْمِتْ الْعُمَلَا",
    "متاحة": "مُتَاحَةْ",
    "متاحه": "مُتَاحَةْ",
    "الصبح": "الصُّبْحْ",
    "لحد": "لِحَدْ",
    "بالليل": "بِاللِّيلْ",
    "أي": "أَيْ",
    "مساعدة": "مُسَاعْدَةْ",
    "مساعده": "مُسَاعْدَةْ",
    "قولي": "أُولِّي",
    "دافع": "دَافِعْ",
    "بيرجع": "بِيِرْجَعْ",
    "تحويل": "تَحْوِيلْ",
    "بنكي": "بَنْكِي",
    "محفظة": "مَحْفَظَةْ",
    "محفظه": "مَحْفَظَةْ",
    "إلكترونية": "إِلِكْتْرُونِيَّةْ",
    "الكترونية": "إِلِكْتْرُونِيَّةْ",
    "أيام": "أَيَّامْ",
}

# Whole words, optionally preceded by the conjunction و / ف (e.g. «وأقدر»).
_PATTERN = re.compile(
    # Not inside a longer word, and not part of a decimal such as «14.5» or «3.14».
    r"(?<![\wً-ْ])(?<!\d[.,٫])([وف]??)("
    + "|".join(sorted(map(re.escape, LEXICON), key=len, reverse=True))
    + r")(?![\wً-ْ])(?![.,٫]\d)"
)


def apply_lexicon(text: str) -> str:
    return _PATTERN.sub(lambda m: m.group(1) + LEXICON[m.group(2)], text)
