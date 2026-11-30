import pytest

from app.utils.arabic import (
    clean_transcript,
    detect_dialect,
    normalize_for_matching,
    word_error_rate,
)


def test_normalization_folds_orthographic_variants():
    assert normalize_for_matching("أُرِيدُ إلغاءَ الطلبيّة") == "اريد الغاء الطلبيه"
    assert normalize_for_matching("مستشفى") == "مستشفي"
    assert normalize_for_matching("طلب رقم ١٢٣؟") == "طلب رقم 123"


def test_clean_transcript_keeps_letters_but_removes_tatweel():
    assert clean_transcript("  مرحـــبا   بيك ") == "مرحبا بيك"


@pytest.mark.parametrize(
    "text,expected",
    [
        ("عايز أعرف الأوردر بتاعي اتأخر ليه", "egyptian"),
        ("هو الشحن بياخد قد إيه لحد البيت؟", "egyptian"),
        ("أريد أن أعرف لماذا تأخر الطلب", "msa"),
        ("هل يمكنني إلغاء الطلب الآن؟", "msa"),
        ("I want to cancel my order", "english"),
    ],
)
def test_dialect_hint(text, expected):
    assert detect_dialect(text) == expected


def test_wer_identical_after_normalization_is_zero():
    assert word_error_rate("أريد إلغاء الطلبية", "اريد الغاء الطلبيه") == 0.0


def test_wer_counts_substitution_deletion_insertion():
    ref = "عايز اغير عنوان الشحن"
    assert word_error_rate(ref, "عايز اغير عنوان التوصيل") == pytest.approx(0.25)  # 1 sub
    assert word_error_rate(ref, "عايز عنوان الشحن") == pytest.approx(0.25)  # 1 del
    assert word_error_rate(ref, "انا عايز اغير عنوان الشحن") == pytest.approx(0.25)  # 1 ins


def test_wer_empty_reference():
    assert word_error_rate("", "") == 0.0
    assert word_error_rate("", "كلام") == 1.0


def test_dialect_markers_are_stored_normalized():
    from app.utils.arabic import _EGYPTIAN_MARKERS, _MSA_MARKERS

    for marker in _EGYPTIAN_MARKERS | _MSA_MARKERS:
        assert normalize_for_matching(marker) == marker, marker
