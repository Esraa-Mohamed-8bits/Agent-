"""Silence trimming between clauses (fixes ~1.15 s of dead air measured between sentences)."""

import struct

from app.speech.tts.pipeline import SilenceTrimmer, pause_after
from app.utils.text_chunker import ClauseChunker

RATE = 24000


def pcm(*segments):
    """segments: (seconds, amplitude) pairs → PCM16 bytes."""
    out = b""
    for seconds, amp in segments:
        out += struct.pack("<h", amp) * int(seconds * RATE)
    return out


def run(trimmer, data, chunk=4801):  # odd chunk size: exercises sample re-alignment
    out = b"".join(trimmer.feed(data[i : i + chunk]) for i in range(0, len(data), chunk))
    return out + trimmer.finish()


def seconds(data):
    return len(data) / 2 / RATE


def test_measured_edge_tts_padding_is_trimmed_to_natural_pause():
    # Like a real clause: 0.2 s lead silence, 1.0 s speech, 0.95 s trailing silence.
    data = pcm((0.2, 0), (1.0, 3000), (0.95, 0))
    out = run(SilenceTrimmer(RATE, lead_s=0.03, tail_s=0.30), data)
    assert abs(seconds(out) - (0.03 + 1.0 + 0.30)) < 0.01


def test_pauses_inside_the_clause_are_kept():
    data = pcm((0.1, 0), (0.5, 3000), (0.25, 0), (0.5, 3000), (0.8, 0))
    out = run(SilenceTrimmer(RATE, lead_s=0.0, tail_s=0.1), data)
    assert abs(seconds(out) - (0.5 + 0.25 + 0.5 + 0.1)) < 0.01


def test_all_silence_produces_nothing():
    assert run(SilenceTrimmer(RATE), pcm((1.0, 0))) == b""


def test_pause_length_follows_punctuation():
    assert pause_after("تمام.") == 0.30 and pause_after("طيب؟") == 0.30
    assert pause_after("الشحن مجاني،") == 0.15
    assert pause_after("أهلًا") == 0.10


def test_only_first_clause_splits_at_commas():
    chunker = ClauseChunker()
    text = (
        "أهلًا بيك، الشحن للإسكندرية بياخد من تلات لخمس أيام عمل، والمصاريف خمسة وسبعين جنيه. "
        "تحب أساعدك في حاجة تانية؟ "
    )
    clauses = chunker.feed(text) + chunker.flush()
    assert clauses[0] == "أهلًا بيك،"  # fast first clause
    assert clauses[1].endswith("جنيه.") and "،" in clauses[1]  # later: whole sentence
    assert clauses[2] == "تحب أساعدك في حاجة تانية؟"
