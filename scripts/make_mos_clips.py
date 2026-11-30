"""Generate clips and a rating sheet for a human listening test (MOS) of the two voices.

Usage (from backend/): PYTHONPATH=. python ../scripts/make_mos_clips.py OUT_DIR

Writes OUT_DIR/clips/<n>.wav (blind: file names do not reveal the voice), the
answer key OUT_DIR/key.csv (keep it from raters), and OUT_DIR/ratings.csv for
raters to fill in: 1–5 for naturalness, pronunciation, and how Egyptian it
sounds. Aggregate with: python ../scripts/make_mos_clips.py OUT_DIR --score
"""

import asyncio
import csv
import random
import statistics
import sys
from pathlib import Path

from app.speech.tts.base import OUTPUT_SAMPLE_RATE, VOICES
from app.speech.tts.edge import EdgeTTS
from app.utils.audio import pcm16_to_wav

REPLIES = [
    "أهلًا بيك في نيوروفا! أقدر أساعدك إزاي النهارده؟",
    "طلبك NV-10234 اتشحن، وهيوصل الجيزة خلال يومين عمل.",
    "الشحن للإسكندرية بياخد من تلات لخمس أيام عمل، والمصاريف خمسة وسبعين جنيه.",
    "تقدر ترجع المنتج خلال أربعتاشر يوم لو العلبة لسه مقفولة.",
    "أنا آسفة جدًا على اللي حصل، هحولك دلوقتي لموظف متخصص.",
    "التقسيط متاح على ستة أو اتناشر شهر من غير فوايد.",
    "ممكن تقولي رقم الطلب عشان أشوفلك حالته؟",
    "تمام، الإيميل اتبعت بنجاح. أقدر أساعدك في حاجة تانية؟",
    "نعتذر عن التأخير، وسيتواصل معك أحد ممثلي خدمة العملاء قريبًا.",
    "الضمان سنة كاملة من تاريخ الشراء، ما عدا الإكسسوارات ستة أشهر.",
]
FIELDS = [
    "clip",
    "naturalness_1to5",
    "pronunciation_1to5",
    "egyptian_accent_1to5",
    "comments",
]


async def synthesise(out: Path) -> list[tuple[str, str, str]]:
    """Write the blind clips; return (clip, voice, text) rows for the answer key."""
    (out / "clips").mkdir(parents=True, exist_ok=True)
    tts = EdgeTTS()
    jobs = [(text, voice) for text in REPLIES for voice in VOICES.values()]
    random.Random(7).shuffle(jobs)
    rows = []
    for n, (text, voice) in enumerate(jobs, 1):
        pcm = b"".join([chunk async for chunk in tts.stream(text, voice)])
        wav = pcm16_to_wav(pcm, OUTPUT_SAMPLE_RATE)
        await asyncio.to_thread((out / "clips" / f"{n:02d}.wav").write_bytes, wav)
        rows.append((f"{n:02d}", voice.id, text))
    return rows


def generate(out: Path) -> None:
    rows = asyncio.run(synthesise(out))
    with open(out / "key.csv", "w", newline="", encoding="utf-8") as key_file:
        writer = csv.writer(key_file)
        writer.writerow(["clip", "voice", "text"])
        writer.writerows(rows)
    with open(out / "ratings.csv", "w", newline="", encoding="utf-8") as rating_file:
        writer = csv.writer(rating_file)
        writer.writerow(FIELDS)
        writer.writerows([clip, "", "", "", ""] for clip, _, _ in rows)
    print(
        f"{len(rows)} clips in {out / 'clips'}; give raters clips/ + ratings.csv only"
    )


def score(out: Path) -> None:
    voice_of = {
        row["clip"]: row["voice"]
        for row in csv.DictReader(open(out / "key.csv", encoding="utf-8"))
    }
    by_voice: dict[str, dict[str, list[float]]] = {}
    for sheet in sorted(out.glob("ratings*.csv")):
        for row in csv.DictReader(open(sheet, encoding="utf-8")):
            for field in FIELDS[1:4]:
                if row.get(field, "").strip():
                    by_voice.setdefault(voice_of[row["clip"]], {}).setdefault(
                        field, []
                    ).append(float(row[field]))
    for voice, fields in by_voice.items():
        parts = [
            f"{f.split('_')[0]} {statistics.mean(v):.2f} (n={len(v)})"
            for f, v in fields.items()
        ]
        print(voice, "|", " | ".join(parts))


if __name__ == "__main__":
    target = Path(sys.argv[1])
    score(target) if "--score" in sys.argv else generate(target)
