from app.utils.text_chunker import ClauseChunker, sanitize_for_speech


def _stream(chunker, text, step=3):
    out = []
    for i in range(0, len(text), step):
        out += chunker.feed(text[i : i + step])
    return out + chunker.flush()


def test_short_greeting_released_first():
    clauses = _stream(ClauseChunker(), "أهلًا بيك! الشحن للقاهرة من يوم لـ 2 يوم عمل.")
    assert clauses == ["أهلًا بيك!", "الشحن للقاهرة من يوم لـ 2 يوم عمل."]


def test_arabic_question_mark_and_comma():
    text = (
        "تمام يا أحمد، طلبك NV-10234 اتشحن وهيوصل خلال يومين عمل. تحب أبعتلك التفاصيل على الإيميل؟"
    )
    clauses = _stream(ClauseChunker(), text)
    assert clauses[-1].endswith("؟")
    assert "".join(clauses).replace(" ", "") == text.replace(" ", "")


def test_decimal_number_not_split():
    clauses = _stream(ClauseChunker(), "السعر 3.5 ألف جنيه تقريبًا لو الدفع كاش عند الاستلام.")
    assert clauses == ["السعر 3.5 ألف جنيه تقريبًا لو الدفع كاش عند الاستلام."]


def test_long_text_without_punctuation_is_split_at_max():
    chunker = ClauseChunker(max_chars=50)
    clauses = _stream(chunker, "كلمة " * 40)
    assert len(clauses) > 1 and all(len(c) <= 50 for c in clauses)


def test_markdown_and_emoji_removed():
    assert sanitize_for_speech("**مهم** جدًا 😊 [الرابط](http://x.y)").split() == [
        "مهم",
        "جدًا",
        "الرابط",
    ]
