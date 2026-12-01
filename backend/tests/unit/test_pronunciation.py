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
