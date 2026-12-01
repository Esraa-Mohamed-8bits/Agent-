from app.speech.pronunciation import apply_lexicon
from app.utils.text_chunker import speakable


def test_confirmed_words_use_egyptian_spelling():
    assert apply_lexicon("أقدر أساعدك إزاي النهارده؟") == "أَأْدَرْ أَسَاعْدَكْ إِزَّايْ إِنَّهَارْدَهْ؟"


def test_conjunction_prefix_and_punctuation():
    assert apply_lexicon("وأقدر، أساعدك.") == "وأَأْدَرْ، أَسَاعْدَكْ."


def test_only_whole_words_are_replaced():
    # «أقدرش» / «الأقدر» are different words and must be left alone.
    assert apply_lexicon("مش أقدرش والأقدر") == "مش أقدرش والأقدر"


def test_idempotent_on_already_respelled_text():
    once = apply_lexicon("أقدر أساعدك")
    assert apply_lexicon(once) == once


def test_spoken_text_only_display_text_unchanged():
    from app.agents.validators import validate_response

    reply = "أهلًا بيك! أقدر أساعدك إزاي النهارده؟"
    assert validate_response(reply).text == reply  # chat shows normal spelling
    assert "أَأْدَرْ" in speakable(reply)  # voice gets the respelling


def test_batch2_sentences_match_the_confirmed_audio():
    # Exactly the four sentences the listener compared.
    cases = {
        "تقدر تدفع كاش عند الاستلام.": "تِأْدَرْ تِدْفَعْ كَاشْ عَنْدْ الاِسْتِلَامْ.",
        "طلبك اتشحن وبياخد يومين.": "طَلَبَكْ اِتْشَحَنْ وبِيَاخُدْ يُومِينْ.",
        "عايز حاجة تانية دلوقتي؟": "عَايِزْ حَاجَةْ تَانْيَةْ دِلْوَأْتِي؟",
        "الشحن مجاني لو الطلب أكتر من تلات آلاف.": "الشَّحْنْ مَجَّانِي لَوْ الطَّلَبْ أَكْتَرْ مِنْ تَلَاتْ تُلَافْ.",
    }
    for written, spoken in cases.items():
        assert apply_lexicon(written) == spoken


def test_phrase_entry_wins_and_single_word_alone_is_untouched():
    assert apply_lexicon("آلاف الطلبات") == "آلاف الطلبات"
    assert apply_lexicon("تلات أيام") == "تَلَاتْ أيام"


def test_longer_words_containing_an_entry_are_untouched():
    for word in ("منتج", "عندك", "طلبكم", "لوحة", "الشحنة"):
        assert apply_lexicon(word) == word


def test_batch3_sentences_match_the_confirmed_audio():
    cases = {
        "ثانية أشوفلك الطلب.": "سَانْيَةْ أَشُوفْلَكْ الطَّلَبْ.",
        "ممكن تقولي رقم الطلب؟": "مُمْكِنْ تِأُولِّي رَأَمْ الطَّلَبْ؟",
        "آسفة جدًا على اللي حصل، هحولك لموظف مختص وهيتواصل معاك.": (
            "آسْفَةْ جِدًّا عَلَى اِللِّي حَصَلْ، هَحَوِّلَكْ لِمُوَظَّفْ مُخْتَصْ وِهَيِتْوَاصِلْ مَعَاكْ."
        ),
        "تحب أبعتلك ملخص المكالمة على الإيميل؟": "تِحِبْ أَبْعَتْلَكْ مُلَخَّصْ المُكَالْمَةْ عَلَى الإِيمِيلْ؟",
    }
    for written, spoken in cases.items():
        assert apply_lexicon(written) == spoken


def test_ordinal_thanya_is_not_respelled_outside_the_confirmed_phrase():
    assert apply_lexicon("المرة ثانية") == "المرة ثانية"


def test_conjunction_prefix_still_works_with_lazy_matching():
    assert apply_lexicon("ومعاك") == "ومَعَاكْ"
    assert apply_lexicon("فممكن") == "فمُمْكِنْ"


def test_batch4_sentences_match_the_confirmed_audio():
    cases = {
        "طلبك لسه قيد التجهيز، وتقدر تلغيه مجانًا.": ("طَلَبَكْ لِسَّهْ أَيْدِ التَّجْهِيزْ، وِتِأْدَرْ تِلْغِيهْ مَجَّانًا."),
        "تقدر ترجع المنتج خلال 14 يوم لو العلبة مقفولة.": (
            "تِأْدَرْ تِرَجَّعْ المُنْتَجْ خِلَالْ أَرْبَعْتَاشَرْ يُومْ لَوْ العِلْبَةْ مَأْفُولَةْ."
        ),
        "كل المنتجات عليها ضمان سنة، والإكسسوارات ستة شهور.": (
            "كُلّْ المُنْتَجَاتْ عَلِيهَا ضَمَانْ سَنَةْ، وِالإِكْسِسْوَارَاتْ سِتَّةْ شُهُورْ."
        ),
        "الفلوس بترجع بنفس طريقة الدفع خلال سبع أيام عمل.": (
            "الفِلُوسْ بِتِرْجَعْ بِنَفْسْ طَرِيأَةْ الدَّفْعْ خِلَالْ سَبَعْ تِيَّامْ عَمَلْ."
        ),
    }
    for written, spoken in cases.items():
        assert apply_lexicon(written) == spoken


def test_context_dependent_words_change_only_inside_their_phrase():
    assert apply_lexicon("الفلوس ترجع") == "الفِلُوسْ ترجع"
    assert apply_lexicon("قيد المراجعة") == "قيد المراجعة"


def test_number_entry_leaves_other_numbers_and_decimals_alone():
    assert apply_lexicon("14 يوم") == "أَرْبَعْتَاشَرْ يُومْ"
    for text in ("1450 جنيه", "140", "14.5", "3.14", "2014", "1 0 2 1 4"):
        assert apply_lexicon(text).split()[0] == text.split()[0]


def test_app_name_is_spoken_without_tanween():
    assert apply_lexicon("أهلًا بيك في سيرا للإلكترونيات! أنا سيرا،") == (
        "أهلًا بيك في سِيرَا للإلكترونيات! أنا سِيرَا،"
    )
