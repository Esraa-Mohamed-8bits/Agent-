# Sira AI — Evaluation (Phase 6)

> **Name change (2026-12-01).** The project was renamed from *Neurova AI* (assistant «نيورا», store *Neurova Electronics*) to **Sira AI** (assistant and store «سيرا»). Results recorded before that quote the old name verbatim; raw outputs in `evaluation/results/` are unchanged.

Every number here was **measured** by the scripts named next to it. Raw outputs
live in `evaluation/results/<timestamp>_<kind>/` (`results.json` + `summary.md`).

> **Data provenance.** All speech results so far use **synthetic audio**
> (Microsoft neural voices reading the test sentences). Synthetic speech is
> cleaner than real callers, so these WER figures are **optimistic**. A
> human-recorded set is planned; the protocol and tooling are ready (§6). Text
> results (intent, agent) use the typed test sentences, not audio.

## 1. Test set

`evaluation/datasets/testset.json`: 30 single-turn customer requests (18
Egyptian, 12 MSA) covering shipping, returns, defects, warranty, payment,
installments, order status, cancellation, hours, branches, complaints, human
escalation, an out-of-knowledge question and an email request with no address.
Each has the expected rule-based intent, the tool the agent should call (if
any), and **required facts** as groups of acceptable alternatives. Five
multi-turn scenarios test memory and confirmation flows.

**Bias note.** The sentences, the intent rules and the system prompt were
written by the same author, so intent and agent scores are likely optimistic.
Every change made to the checker after seeing results is listed in the file's
`_changelog` (two entries, both false negatives where a correct reply was
marked wrong).

## 2. Intent classification (rule-based, offline)

`python evaluation/run_eval.py intent`

| dialect | accuracy |
|---|---|
| Egyptian | 17/18 (94%) |
| MSA | 11/12 (92%) |
| **all** | **28/30 (93%)** |

Errors: "الفلوس بترجع إمتى…" (refund) → `other`; "أود تغيير عنوان التوصيل للطلب…"
→ `order_status` instead of `shipping`. The rules were **not** tuned on this set,
to avoid overfitting it. Rule intents only drive routing (yes/no confirmations)
and analytics. Open-ended understanding is the LLM's job (§4).

## 3. Speech-to-text (Groq Whisper, synthetic audio)

`python scripts/make_testset_audio.py DIR` (30 sentences × 2 Egyptian voices
= 60 clips), then `python evaluation/run_eval.py stt DIR`. WER is computed on
normalised Arabic (alef / yaa / taa-marbuta folding, no diacritics or
punctuation). Corpus WER = total edits / total reference words.

| model | Egyptian (36) | MSA (24) | all (60) | median latency |
|---|---|---|---|---|
| whisper-large-v3-turbo | 0.308 | 0.203 | 0.263 | 235 ms |
| whisper-large-v3 | **0.288** | **0.196** | **0.249** | 248 ms |

**Where the errors are.** The 10 clips containing an order number dominate the
error. The TTS reads "NV-10234" as «إن في شرطة …», and Whisper writes it back as words
or split digits («أن في شرطة الواحد صفر إثنان ثلاث أربعة»). Without those clips:

| model | Egyptian (30) | MSA (20) | all (50) |
|---|---|---|---|
| whisper-large-v3-turbo | **0.225** | 0.045 | **0.156** |
| whisper-large-v3 | 0.253 | **0.027** | 0.167 |

So **Egyptian dialect is ~5–9× harder than MSA** for both models, and neither
model is clearly better overall. Typical Egyptian errors: «بياخد قد إيه» → «بيخقد A»,
«اتشحن» → «التشحن».

**Order-number recovery** (`normalize_spoken_order_ids`, applied to every
transcript before the agent sees it), re-measured offline on the same real
Whisper outputs:

| model | exact `NV-xxxxx` before | after |
|---|---|---|
| whisper-large-v3-turbo | 0/10 | 9/10 |
| whisper-large-v3 | 3/10 | **10/10** |

**Decision:** `whisper-large-v3` is the default. It is equal within noise on everyday
Egyptian text, better on MSA, and better on order numbers, which the tools
depend on. Order numbers are now also *spoken* digit by digit by the agent
(`speakable()`), instead of the TTS reading the hyphen aloud. This must be
re-checked on human recordings.

## 4. Agent (real LLM through the full LangGraph workflow, text input)

`python evaluation/run_eval.py agent` (Groq free tier, default `qwen/qwen3.8-27b`,
rate-limit fallback enabled as in production). One run per item. Three runs, with
fixes between them:

| run | change before the run | single-turn pass | facts | right tool | multi-turn | answering models (calls) |
|---|---|---|---|---|---|---|
| A (22:16) | — | 27/30 | 23/25 | 5/6 | 4/5 | not recorded |
| B (22:28) | empty-reply fallback; summary prompt; ms06 checker fix | 27/30 | 25/25 | 4/6 | 2/5 | not recorded (many rate limits) |
| C (22:47) | escalation guard; cancellation/escalation prompt rules; model tracking; eg17 checker fix | **28/30** | 24/25 | **6/6** | 3/5 | gpt-oss-120b 31, **Qwen 7**, gpt-oss-20b 1 |

Across all runs: **0 errors**, **0 invented numbers** (after the eg17 checker fix),
and **0 fabricated prices** for the out-of-knowledge question (iPhone 17).

**The most important finding is a capacity limit, not a quality score.** Run C was
supposed to measure Qwen, but Qwen answered only 7 of 30 single turns. Logging the
provider's 429 message showed why: **200,000 tokens per day per model** on the free
tier, already used up by the day's development runs. Each call *requests* about
2,060 tokens (≈1,630 prompt + the reply cap), so the default model serves only
≈95 calls (≈60–90 turns) per day. After that, fallbacks answer. The reply cap was
lowered 400 → 300 tokens as a result. Qwen-only quality needs a re-run on a fresh
daily budget: `python evaluation/run_eval.py agent`.

**Failures by cause (run C):**
- Asked for an order number instead of answering a return-policy question
  (eg04 on Qwen; mt4 on gpt-oss-120b), despite a prompt rule against it.
- Called `propose_email` before knowing the address (eg18, gpt-oss-120b). The tool
  rejected it, so nothing was proposed, but it is still a forbidden call.
- mt1 (gpt-oss-120b): turn 3 asked for an address instead of answering "where is it?".
  The final turn did remember the name.

**Problems found by evaluation and fixed (with regression tests):** replies that
claimed an escalation without filing it (now filed automatically); empty replies
after a tool call (now retried on the next model); invisible characters in a
fallback model's output; order numbers spoken with the hyphen as «شرطة».

**LLM time to first token** (from turn start, includes tool round trips): run C
median 713 ms, p90 1,144 ms (mostly gpt-oss-120b); run B median 392 ms, p90 844 ms.

## 5. Latency optimisation: HTTP connection reuse

httpx closes idle connections after 5 s by default; voice turns are usually
further apart. Measured from the dev container (8 s gaps, 6 requests each):

| keep-alive | request latency (ms) | median |
|---|---|---|
| 5 s (default) | 463, 120, 205, 130, 304, 130 | 168 |
| 120 s | 116, 122, 280, 127, 127, 122 | 125 |

Adopted: 120 s keep-alive for all provider clients, plus a startup warm-up
request. The gain here is small (~40 ms) because the container's proxy keeps its
own upstream connections; a direct deployment pays a full TLS handshake instead
and should gain more. That has not been measured.

## 5b. End-to-end voice latency after Phase 6

`scripts/benchmark_latency.py` over the real WebSocket (same 3 synthetic clips
as Phase 4, female voice, 3 runs each). Answering model: **gpt-oss-120b** (Qwen's
daily budget was exhausted).

| | p50 | p90 | max | turns < 3 s | p50 incl. +0.5 s VAD |
|---|---|---|---|---|---|
| Phase 4 run C (before) | 2.35 s | 3.48 s | 3.48 s | 7/9 | 2.85 s |
| **Phase 6** | **2.02 s** | 3.21 s | 3.21 s | 8/9 | 2.52 s |

The order-number question (eg1) is now answered correctly in all three runs. Before,
the dropped digit made the agent ask the customer to repeat the number. Speech
synthesis is still the largest and most variable stage (0.39–1.79 s to first audio).
The answering model also changed between the two runs, so the latency
difference cannot be credited to any single fix.

## 6. Human evaluation: protocol and tooling (ready, not yet run)

1. **Recordings.** Open `http://localhost:8000/recorder.html`. Each speaker
   enters a code (no names), reads the 30 sentences naturally, and saves
   `id__speaker.wav` files into `evaluation/datasets/human/`. Target: ≥ 4
   speakers (mixed gender), so ≥ 120 utterances.
2. **WER on human speech:** `python evaluation/run_eval.py stt evaluation/datasets/human --tag human`.
3. **End-to-end latency on human speech:** `scripts/benchmark_latency.py` and
   the browser test `frontend/e2e/voice-e2e.cjs` with a recorded file.
4. **Voice quality (MOS).** `python scripts/make_mos_clips.py OUT` creates 20
   blind clips (10 replies × 2 voices) plus `ratings.csv`. Each rater scores 1–5
   for naturalness, pronunciation and Egyptian accent. Aggregate with
   `--score`. Target: ≥ 5 raters.

## 7. Formal Arabic in replies (2026-12-01)

**Problem reported by a user:** replies sound like formal Arabic (MSA) instead of Egyptian.

**Measured on saved replies to Egyptian questions**, counting typical MSA words
(`MSA_WORDS` in `run_eval.py`: يستغرق، سيتواصل، يمكنك، الآن، هل …):

| answering model | replies with MSA words |
|---|---|
| qwen/qwen3.8-27b (default) | 0/6 |
| openai/gpt-oss-120b (rate-limit fallback) | 4/12 (33%) |

So formal replies come mainly from the **fallback model**, which answers when
the default model's free daily budget (200k tokens, §4) is exhausted. That budget
is shared by everything using the same Groq key, including evaluation runs.

**Prompt change tested (A/B, same 10 Egyptian questions, gpt-oss-120b alone):**
a one-line list of Egyptian replacements for common formal words.

| prompt | replies with MSA words | facts correct |
|---|---|---|
| before | 1/10 (يستغرق) | 10/10 |
| after | 1/10 (إذا) | 8/10* |

\*Two "after" items hit the model's own rate limit (fallback disabled for the
test), not wrong answers. **No measurable difference at n = 10.** The one formal
reply from "before" became Egyptian (بيستغرق → بياخد), but another formal word
appeared. The rule is kept (≈60 extra tokens per call) but is unproven. The
effective remedy is keeping the default model within its daily budget.

## 8. Pronunciation lexicon (listening-driven)

The voice engine receives Arabic without vowel marks and falls back to formal
(MSA) pronunciations, e.g. «أقدر» with a hard ق. A listener compared «أقدر
أساعدك إزاي النهارده؟» in three spellings × two voices (as written; with vowel
marks; Egyptian spelling with ق → ء) and judged the **Egyptian spelling closest**.
`backend/app/speech/pronunciation.py` maps those four words to that spelling. It
applies only to the text sent to the voice engine; the chat shows normal spelling.
Entries are added only after a listener confirms them. A second comparison
(version 3 / finer Egyptian vowels without case endings / the same 8% slower) chose
**finer vowels at normal speed for both voices**, which is now the lexicon spelling.
A third comparison played four everyday reply sentences (payment, shipping, follow-up,
free-shipping threshold) as written and respelled; the listener judged the
**respelling better in all four**, so every word in them was added (batch 2,
including the linked phrase «تلات آلاف» → «تَلَاتْ تُلَافْ»). Whole words only: longer
words such as «عندك» or «الشحنة» are not changed.
A fourth comparison (batch 3: "one moment", asking for the order number, an apology
with escalation, offering the call summary by email) was again judged **better
respelled in all four**. «ثانية» is respelled only in the confirmed phrase «ثانية
أشوفلك», because on its own it also means "second (ordinal)". The lexicon then had 62
entries, all from sentences a listener compared. It also applies to MSA replies, so
a word like «رقم» is spoken the Egyptian way there too; this has not been
listener-tested.
Batch 4 (order status, returns, warranty, refunds) was again judged better respelled
in all four. Words whose reading depends on context went in only as the confirmed
phrases («ترجع المنتج», «قيد التجهيز», the linked «سبع أيام» → «سَبَعْ تِيَّامْ»). One
number was confirmed: «14» → «أربعتاشر». Other numbers are still read by the voice
engine, and decimals such as «14.5» are left alone. The lexicon now has 96 entries
from 17 compared sentences.

**Bug found after a listener reported "no change" (2026-12-01):** the voice
preview (and `POST /api/v1/tts/synthesize`) sent the text to the voice engine
*without* the lexicon. Only conversation replies used it. The preview sentence is
the first phrase that was reported («أقدر أساعدك إزاي النهارده؟»), so the preview
kept the old pronunciation. Browsers also cached the preview for 24 h. Both paths
now apply the lexicon, and previews are revalidated (ETag). Regression tests check
the exact text that reaches the voice engine on all three paths.
The app name «سيرا» was read with tanween («سيرًا»). Four spellings were compared in
both voices; «سِيرَا» was judged best and is now in the lexicon (97 entries).

**General rules tested and rejected (2026-12-03).** The lexicon covers about 31% of
the words in 110 real saved replies (1,830 words). To cover the rest, three
general rules were tested by ear on three real replies: a final sukun on every
word, Egyptian number words («خمسة وسبعين»، «تلات تلاف»), and ق → ء. The listener
judged the **current output (lexicon only) best** in all three sentences, so none
of the rules was adopted. Coverage grows only through listener-confirmed words.

**Batch 5 (2026-12-03): the most frequent uncovered words.** Five real replies
containing the most frequent words the lexicon missed (تمام، عشان، الضمان، محتاج،
مساعدة، تاريخ الشراء، خدمة العملاء، تحويل، أيام …) were compared by ear; the
respelling was judged better in all five. The lexicon now has 132 entries.
Coverage on the same 110 real replies (1,830 words, same counting method): **31% →
40%** of words.
