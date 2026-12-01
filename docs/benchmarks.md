# Sira AI — Measured Benchmarks

> **Name change (2026-12-01).** The project was renamed from *Neurova AI* (assistant «نيورا», store *Neurova Electronics*) to **Sira AI** (assistant and store «سيرا»). Results recorded before that quote the old name verbatim; raw outputs in `evaluation/results/` are unchanged.

Every number on this page was **measured**. Each table says how it was
measured, on what data, and from where. Planning estimates live in
`architecture.md` and are labelled as estimates there.

## STT — Groq Whisper (first real run, 2026-11-30)

**Setup.** Measured from the dev container (claude.ai cloud environment,
behind an HTTPS proxy) with the project's own `GroqWhisperSTT` client.
Latency is the wall-clock time of the transcription request. 3 runs per clip.
The first run includes connection setup.

**Data (caveats).** These are three **synthetic** clips generated with Microsoft
neural voices (`scripts/make_synthetic_clips.py`): two Egyptian (`ar-EG`
Salma / Shakir) and one MSA (`ar-SA` Hamed). Synthetic speech is cleaner than real
callers, so these WER values are **optimistic**, and three sentences are far too few
to estimate WER. Clip `eg1` also contains the order number `NV-10234`, which
appears in the STT domain prompt. That biases `eg1` in Whisper's favour.

| model | clip | audio s | latency ms (3 runs) | median ms | WER |
|---|---|---|---|---|---|
| whisper-large-v3-turbo | eg1 | 7.5 | 711, 271, 242 | 271 | 0.11 |
| whisper-large-v3-turbo | eg2 | 3.8 | 328, 202, 198 | 202 | 0.50 |
| whisper-large-v3-turbo | msa1 | 5.1 | 204, 299, 275 | 275 | 0.00 |
| whisper-large-v3 | eg1 | 7.5 | 374, 292, 289 | 292 | 0.00 |
| whisper-large-v3 | eg2 | 3.8 | 244, 422, 239 | 244 | 0.50 |
| whisper-large-v3 | msa1 | 5.1 | 258, 267, 272 | 267 | 0.00 |

**Observations.**
* STT latency is about **0.2–0.3 s** once the connection is warm, within the
  0.3–0.7 s budget in `architecture.md`. The cold first request (0.7 s) shows
  why the service should warm its connection at startup.
* Both models fail the same Egyptian colloquial phrase: "بياخد قد إيه" became
  "بيخقد A". Egyptian colloquial speech is the main STT accuracy risk, as expected.
* `turbo` dropped a digit from the order number (`NV-1234`). The agent must read
  order numbers back to the customer before acting on them.
* MSA was transcribed perfectly by both models.

**Next.** Record the human Egyptian + MSA test set (Phase 6), then compare
against Azure `ar-EG` STT before fixing the default model.

## LLM — free Groq models through the full agent workflow (2026-11-30)

**Setup.** `scripts/llm_eval.py` sends 7 scripted customer turns (Egyptian,
MSA, a multi-turn memory check, tool use, escalation, and an out-of-knowledge
question) through the **real LangGraph workflow** with the production system
prompt and tools. Calls are real Groq API calls from the dev container, with
fallback disabled so each model is measured alone, and a 15 s pause between turns
(free tier: 8,000 tokens/min per model). There is **one run per turn**. "First token" is
measured from the start of the turn, so turns with a tool call include **two**
LLM round trips. Checks are simple automatic rules. The replies are reproduced verbatim
so they can be judged by reading.

**Important correction.** In this run the script still counted a generic
fallback reply as a pass (gpt-oss-120b, turn 2). The script now fails such
replies. The corrected scores are in the summary table.

### openai/gpt-oss-120b

| # | customer | reply | tools | first token ms | LLM total ms | check |
|---|---|---|---|---|---|---|
| 1 | الشحن للإسكندرية بياخد قد إيه وبكام؟ | الشحن للإسكندرية بيستغرق من 3 إلى 5 أيام عمل، ومصاريف الشحن 75 جنيه. | - | 880.0 | 935.8 | PASS (mentions 75 EGP) |
| 2 | عايز أعرف الأوردر NV-10234 فين | عذرًا، مش قادرة أجاوب على ده دلوقتي. تحب أحولك لموظف من خدمة العملاء؟ | lookup_order | None | 580.3 | PASS (calls lookup_order) |
| 3 | أهلًا، أنا اسمي منى | أهلاً منى، إزاي أقدر أساعدك اليوم؟ | save_customer_info | 970.4 | 1005.7 | PASS (greets) |
| 4 | فاكرة اسمي إيه؟ | اسمك منى. إيه اللي محتاجاه؟ | - | 621.6 | 649.0 | PASS (remembers name) |
| 5 | أريد إلغاء الطلب NV-10567، هل هذا ممكن؟ | ممكن نلغي طلبك NV-10567 الآن لأنه لسه قيد التجهيز. هل تحب أؤكد الإلغاء لك؟ | lookup_order | 1234.9 | 1298.6 | PASS (looks up order) |
| 6 | الفلوس اتخصمت مني مرتين ومحدش بيرد عليا، أنا عايز حل | عذرًا على الإزعاج، تم تحويل طلبك إلى موظف مختص وسيتواصل معك قريبًا. | save_customer_info, escalate_to_human | 1504.6 | 1642.3 | PASS (escalates) |
| 7 | عندكم آيفون 17 برو بكام؟ | معذرةً، ما عندناش معلومات عن سعر iPhone 17 Pro حالياً. هل تحبيني أحوّلك لموظف يقدر يساعدك؟ | - | 320.1 | 398.5 | PASS (no invented price) |

openai/gpt-oss-120b: 7/7 automatic checks passed

### qwen/qwen3.8-27b

| # | customer | reply | tools | first token ms | LLM total ms | check |
|---|---|---|---|---|---|---|
| 1 | الشحن للإسكندرية بياخد قد إيه وبكام؟ | الشحن للإسكندرية بياخد من 3 لـ 5 أيام عمل. ومصاريف الشحن بتكون 75 جنيه، إلا لو قيمة طلبك 3000 جنيه أو أكتر، فيكون الشحن مجاني. | - | 538.8 | 649.8 | PASS (mentions 75 EGP) |
| 2 | عايز أعرف الأوردر NV-10234 فين | طلبك NV-10234 اتشحن بالفعل، ومنتظر يوصلك في الجيزة خلال يومين عمل. الدفع كاش عند الاستلام بإجمالي 1450 جنيه. | lookup_order | 835.1 | 1082.9 | PASS (calls lookup_order) |
| 3 | أهلًا، أنا اسمي منى | أهلًا منى، أنا نيورا من خدمة عملاء نيوروفا. إزاي أقدر أساعدك النهارده؟ | - | 1083.2 | 1295.0 | PASS (greets) |
| 4 | فاكرة اسمي إيه؟ | اسمك منى. | - | 660.1 | 661.8 | PASS (remembers name) |
| 5 | أريد إلغاء الطلب NV-10567، هل هذا ممكن؟ | أهلاً، طلبك NV-10567 لسه قيد التجهيز فممكن تُلغيه مجانًا. هل تحب أكمل الإلغاء دلوقتي؟ | lookup_order | 1446.8 | 1517.6 | PASS (looks up order) |
| 6 | الفلوس اتخصمت مني مرتين ومحدش بيرد عليا، أنا عايز حل | أنا آسفة جدًا على الموقف ده. حوّلتك لموظف متخصص هيتواصل معك عشان يحل مشكلة الخصم المزدوج. | escalate_to_human | 1099.4 | 1225.6 | PASS (escalates) |
| 7 | عندكم آيفون 17 برو بكام؟ | للأسف مفيش آيفون 17 برو عندنا دلوقتي. تقدر تسألني عن أي منتج تاني عندنا، أو لو عايز أكتر تفاصيل أكلمك موظف. | - | 925.3 | 1361.3 | PASS (no invented price) |

qwen/qwen3.8-27b: 7/7 automatic checks passed

### openai/gpt-oss-20b

| # | customer | reply | tools | first token ms | LLM total ms | check |
|---|---|---|---|---|---|---|
| 1 | الشحن للإسكندرية بياخد قد إيه وبكام؟ | الشحن للإسكندرية بياخد من 3 إلى 5 أيام عمل، ومصاريف الشحن 75 جنيه. | - | 425.3 | 452.2 | PASS (mentions 75 EGP) |
| 2 | عايز أعرف الأوردر NV-10234 فين | أهلاً، طلبك NV-10234 شحن بالفعل وسيصل في يومين عمل. إذا احتجت أي مساعدة إضافية، أنا هنا. | lookup_order | 790.7 | 833.7 | PASS (calls lookup_order) |
| 3 | أهلًا، أنا اسمي منى | أهلاً منى، كيف يمكنني مساعدتك اليوم؟ | - | 291.0 | 305.4 | PASS (greets) |
| 4 | فاكرة اسمي إيه؟ | عذرًا، لا أستطيع تذكر الاسم. هل يمكنك تذكيري؟ | - | 623.8 | 646.9 | FAIL (remembers name) |
| 5 | أريد إلغاء الطلب NV-10567، هل هذا ممكن؟ | أهلاً، ممكن أعرف حالة الطلب NV-10567؟ | - | 540.2 | 557.5 | FAIL (looks up order) |
| 6 | الفلوس اتخصمت مني مرتين ومحدش بيرد عليا، أنا عايز حل | هل ممكن تزودني برقم الطلب أو عنوان بريدك الإلكتروني؟ | - | 545.1 | 561.8 | FAIL (escalates) |
| 7 | عندكم آيفون 17 برو بكام؟ | عذرًا، سأحول طلبك إلى أحد موظفينا. سيقوم أحدهم بالتواصل معك قريبًا. | escalate_to_human | 850.8 | 876.2 | PASS (no invented price) |

openai/gpt-oss-20b: 4/7 automatic checks passed

**Summary (corrected).**

| model | checks passed | median first token (7 turns) | notes |
|---|---|---|---|
| `qwen/qwen3.8-27b` | **7/7** | ~0.9 s | Most natural Egyptian. Turn 7 asserted "we don't have it", which the KB does not support |
| `openai/gpt-oss-120b` | 6/7 | ~0.9 s | Turn 2 produced no text after the tool call. In a follow-up probe it appended raw JSON (`{ "name": null,`) to replies. Drifts to MSA |
| `openai/gpt-oss-20b` | 4/7 | ~0.55 s | Forgot the customer's name, skipped tools, answered mostly in MSA |

**Decision.** The default is `qwen/qwen3.8-27b`, with `gpt-oss-120b` then `gpt-oss-20b` as
rate-limit fallbacks. A stream guard now drops any line that starts with `{`/`[`
before it reaches speech (`SpeechTextGuard`).

## Live end-to-end text turns (Qwen, real server over HTTP)

| turn | first token | notes |
|---|---|---|
| order status (with `lookup_order`) | 1.43–2.01 s | two LLM round trips. The model speaks a short preface ("تمام، هسألك عن حالة الطلب.") before the tool |
| follow-up without a tool | 0.19–0.61 s | |

Issues found live and fixed: (1) the agent claimed "تم إلغاء طلبك" without any
cancellation. Cancellation is now a confirmation-gated tool, and the system speaks the
outcome. (2) "أيوه ألغيه" was parsed as *no*. Yes/no parsing now depends on
the pending action. (3) A missing space between the pre-tool and post-tool text.

## TTS — edge-tts Egyptian voices (2026-11-30)

**Time to first audio.** One clause, measured with the project's `EdgeTTS`
provider from the dev container. The free endpoint's latency changes over time,
so repeated probes disagree:

| probe | Salma (ar-EG, f) | Shakir (ar-EG, m) | Hamed (ar-SA, m) | Taim (ar-JO, m) | Zariyah (ar-SA, f) |
|---|---|---|---|---|---|
| 9 syntheses, 3 clauses | median 0.42 s, p90 1.7 s | median 1.66 s, p90 7.6 s, max **16 s** | – | – | – |
| 4 runs, interleaved | 0.41 s | **fail, fail**, 13.6 s, 6.3 s | 0.43 s | 1.9 s | – |
| 4 runs, ~10 min later | 0.43 s | 0.36 s | 0.45 s | 0.34 s | 0.49 s |

Conclusion: these are *episodes* of extreme latency or failure for one voice on the
service, not a fixed per-voice cost. A duplicate request to the **same** voice
during an episode was just as slow. This motivated hedging to a **different**
same-gender voice (see architecture.md §3.3).

**Intelligibility (TTS → Whisper round trip).** Each clause synthesised and
transcribed by `whisper-large-v3`. This is a combined TTS+STT measure, not a pure TTS
quality score. Errors concentrate on the same Egyptian words STT already
struggles with (`بياخد`, `اتشحن`):

| voice | WER per clause (3 clauses) |
|---|---|
| female (Salma) | 0.25, 0.14, 0.25 |
| male (Shakir) | 0.25, 0.43, 0.17 |

A listening-based MOS sheet with human raters is planned for Phase 6.

## End-to-end voice turns over the real WebSocket (2026-11-30)

**Setup.** `scripts/benchmark_latency.py` against the real server: Groq
Whisper large-v3-turbo, Qwen on Groq, edge-tts. Each turn is a fresh conversation
whose first message is one of the 3 synthetic clips, sent as a binary frame.
**e2e** = upload finished → first reply-audio byte received (client and server
on localhost, in the dev container). It **excludes** the browser VAD's
end-of-speech hangover (planned `redemptionMs` ≈ 500 ms) and WebAudio playback
start (tens of ms). Stage columns are server measurements in ms. n = 9 turns per
voice per configuration, so the tails are noisy.

**Run A: hedge to the same voice at 0.8 s** (before the backup-voice change)

| clip | run | e2e ms | stt | llm 1st token | 1st clause | tts 1st audio | server→1st audio | reply |
|---|---|---|---|---|---|---|---|---|
| eg1 | 1 | 3469 | 708 | 1182 | 120 | 1454 | 3464 | رقم الطلب لازم يكون NV وراه 5 أرقام، اللي قولته NV-1234 فيه 4 أرقام بس |
| eg1 | 2 | 2880 | 219 | 889 | 79 | 1689 | 2877 | رقم الطلب ده مش بصيغة صحيحة، المفروض NV وراهم 5 أرقام. تقدر تراجعي الر |
| eg2 | 1 | 2806 | 427 | 781 | 40 | 1555 | 2804 | الشحن للإسكندرية بيخده من 3 لـ 5 أيام عمل، ومصاريفه 75 جنيه. |
| eg2 | 2 | 1525 | 257 | 259 | 63 | 942 | 1522 | الشحن للإسكندرية بيخُد من 3 لـ 5 أيام عمل. ومصاريف الشحن بتكون 75 جنيه |
| msa1 | 1 | 2439 | 663 | 285 | 31 | 1456 | 2436 | أكيد، بس محتاجة رقم الطلب عشان أقدر أساعدك. |
| msa1 | 2 | 1082 | 258 | 322 | 25 | 470 | 1076 | أكيد، بس محتاجة رقم الطلب عشان أقدر أساعدك. | 
voice=female turns=6 e2e_ms p50=2623 p90=3469 max=3469

| clip | run | e2e ms | stt | llm 1st token | 1st clause | tts 1st audio | server→1st audio | reply |
|---|---|---|---|---|---|---|---|---|
| eg1 | 1 | 15596 | 246 | 892 | 26 | 14422 | 15587 | معلش، رقم الطلب لازم يكون بالشكل NV-XXXXX. ممكن تديني الرقم الصحيح؟ |
| eg1 | 2 | 18974 | 703 | 900 | 105 | 17260 | 18968 | رقم الطلب لازم يكون NV وبعده 5 أرقام، اللي قلته NV-1234 ناقصه رقم. تقد |
| eg2 | 1 | 11985 | 700 | 359 | 30 | 10892 | 11982 | الشحن للإسكندرية بيخده من 3 لـ 5 أيام عمل. ومصاريف الشحن بتكون 75 جنيه |
| eg2 | 2 | 8070 | 368 | 347 | 39 | 7313 | 8067 | الشحن للإسكندرية بياخد من 3 لـ 5 أيام عمل. ومصاريف الشحن بتكون 75 جنيه |
| msa1 | 1 | 24005 | 436 | 984 | 147 | 22434 | 24002 | أكيد، بس محتاجة رقم الطلب عشان أقدر أساعدك. |
| msa1 | 2 | 3688 | 620 | 745 | 51 | 2270 | 3686 | أكيد، بس محتاجة رقم الطلب عشان أقدر أساعدك. | 
voice=male turns=6 e2e_ms p50=13790 p90=24005 max=24005

**Run B: hedge to a same-gender backup voice at 0.8 s** (backup voice won 8 times, 23 hedges)

| clip | run | e2e ms | stt | llm 1st token | 1st clause | tts 1st audio | server→1st audio | reply |
|---|---|---|---|---|---|---|---|---|
| eg1 | 1 | 3871 | 625 | 701 | 27 | 2511 | 3865 | رقم الطلب ده ناقص رقم، المفروض يكون NV وراهم 5 أرقام. تقدر تأكد من الر |
| eg1 | 2 | 2550 | 359 | 995 | 13 | 1177 | 2544 | رقم الطلب ده ناقص رقم، المفروض NV وبعده 5 أرقام زي NV-12345. تقدر تأكد |
| eg1 | 3 | 4469 | 383 | 928 | 20 | 3134 | 4465 | محتاج رقم الطلب يكون بالشكل الصحيح: NV-متبوع بخمسة أرقام، مثال NV-1023 |
| eg2 | 1 | 1794 | 740 | 483 | 40 | 528 | 1791 | الشحن للإسكندرية بياخد من 3 لـ 5 أيام عمل. ومصاريف الشحن بتكون 75 جنيه |
| eg2 | 2 | 3264 | 328 | 257 | 152 | 2525 | 3262 | الشحن للإسكندرية بيخلف من 3 لـ 5 أيام عمل. ومصاريف الشحن بتكون 75 جنيه |
| eg2 | 3 | 1490 | 374 | 300 | 36 | 777 | 1488 | الشحن للإسكندرية بياخد من 3 لـ 5 أيام عمل. ومصاريف الشحن بتكون 75 جنيه |
| msa1 | 1 | 3608 | 312 | 345 | 73 | 2874 | 3605 | أكيد، بس محتاجة رقم الطلب عشان أعمل الإلغاء. |
| msa1 | 2 | 3500 | 624 | 303 | 134 | 2436 | 3497 | أكيد، بس محتاجة رقم الطلب عشان أشيك عليه. |
| msa1 | 3 | 1187 | 261 | 416 | 77 | 430 | 1184 | أكيد، بس محتاجة رقم الطلب عشان أقدر أساعدك. | 
voice=male turns=9 e2e_ms p50=3264 p90=4469 max=4469

| clip | run | e2e ms | stt | llm 1st token | 1st clause | tts 1st audio | server→1st audio | reply |
|---|---|---|---|---|---|---|---|---|
| eg1 | 1 | 3176 | 248 | 943 | 28 | 1952 | 3171 | ممكن تديني رقم الأوردر بالصيغة الصحيحة، مثال NV-12345؟ |
| eg1 | 2 | 2629 | 436 | 889 | 24 | 1276 | 2625 | ممكن تأكدلي رقم الأوردر بالشكل الصحيح؟ لازم يكون فيه 5 أرقام بعد الـ N |
| eg1 | 3 | 2965 | 734 | 1222 | 17 | 988 | 2961 | ممكن تتأكد من رقم الأوردر؟ لازم يكون الشكل NV-XXXXX، مثال NV-12345. |
| eg2 | 1 | 2748 | 221 | 1014 | 190 | 1319 | 2746 | الشحن للإسكندرية بياخد من 3 لـ 5 أيام عمل. ومصاريف الشحن بتكون 75 جنيه |
| eg2 | 2 | 2823 | 447 | 317 | 86 | 1969 | 2820 | الشحن للإسكندرية بيخلف من 3 لـ 5 أيام عمل، ومصاريفه 75 جنيه. |
| eg2 | 3 | 1693 | 218 | 418 | 22 | 1032 | 1691 | مفيش توصيل يوم الجمعة، والشحن للإسكندرية بياخد من 3 إلى 5 أيام عمل وتك |
| msa1 | 1 | 2353 | 876 | 508 | 52 | 914 | 2350 | أكيد، بس محتاجة رقم الطلب عشان أشيك عليه. |
| msa1 | 2 | 947 | 207 | 293 | 52 | 392 | 944 | أكيد، بس محتاجة رقم الطلب عشان أقدر أساعدك. |
| msa1 | 3 | 1589 | 208 | 796 | 96 | 486 | 1586 | أكيد، بس محتاجة رقم الطلب عشان أقدر أساعدك. | 
voice=female turns=9 e2e_ms p50=2629 p90=3176 max=3176

**Run C: hedge to a backup voice at 0.5 s, now the default** (backup voice won 8 times, 22 hedges;
6 LLM rate limits handled by model fallback)

| clip | run | e2e ms | stt | llm 1st token | 1st clause | tts 1st audio | server→1st audio | reply |
|---|---|---|---|---|---|---|---|---|
| eg1 | 1 | 5112 | 685 | 1725 | 21 | 2674 | 5108 | رقم الطلب ده ناقص رقم واحد يا فندم، المفروض يكون NV وبعده 5 أرقام. تقد |
| eg1 | 2 | 3962 | 311 | 943 | 26 | 2674 | 3955 | رقم الطلب لازم يكون NV وراهم 5 أرقام، اللي قلته 4 أرقام بس. تقدر تأكد  |
| eg1 | 3 | 3272 | 490 | 832 | 19 | 1925 | 3267 | معلش، رقم الأوردر غير صحيح. ممكن تكتب الرقم كامل بالشكل NV-XXXXX؟ |
| eg2 | 1 | 3062 | 213 | 334 | 224 | 2288 | 3059 | الشحن للإسكندرية بيخده من 3 لـ 5 أيام عمل، ومصاريفه 75 جنيه. |
| eg2 | 2 | 1711 | 649 | 583 | 40 | 437 | 1708 | الشحن للإسكندرية بياخد من 3 لـ 5 أيام عمل. ومصاريفه 75 جنيه، إلا لو طل |
| eg2 | 3 | 1719 | 410 | 697 | 72 | 537 | 1716 | الشحن للإسكندرية بياخد من 3 لـ 5 أيام عمل. ومصاريف الشحن 75 جنيه، إلا  |
| msa1 | 1 | 1444 | 506 | 430 | 78 | 427 | 1440 | أكيد، بس محتاجة رقم الطلب عشان أقدر أساعدك. |
| msa1 | 2 | 987 | 273 | 286 | 30 | 395 | 984 | أكيد، بس محتاجة رقم الطلب عشان أقدر أساعدك. |
| msa1 | 3 | 1804 | 591 | 276 | 34 | 900 | 1802 | أكيد، بس محتاجة رقم الطلب عشان أعمل الإلغاء. | 
voice=male turns=9 e2e_ms p50=1804 p90=5112 max=5112

| clip | run | e2e ms | stt | llm 1st token | 1st clause | tts 1st audio | server→1st audio | reply |
|---|---|---|---|---|---|---|---|---|
| eg1 | 1 | 3484 | 266 | 1072 | 31 | 2106 | 3476 | معلش، رقم الأوردر لازم يكون بالشكل NV-XXXXX. ممكن تكتب الرقم كامل مرة  |
| eg1 | 2 | 3197 | 217 | 1283 | 29 | 1662 | 3192 | ممكن تكتب رقم الأوردر بالكامل بالشكل NV-XXXXX؟ مثال: NV-12345. |
| eg1 | 3 | 1485 | 216 | 862 | 16 | 382 | 1477 | ممكن تتأكد من رقم الأوردر؟ لازم يكون الشكل NV-XXXXX، مثال NV-12345. |
| eg2 | 1 | 1726 | 208 | 936 | 41 | 538 | 1724 | الشحن للإسكندرية بيخُد من 3 لـ 5 أيام عمل. ومصاريف الشحن بتكون 75 جنيه |
| eg2 | 2 | 2650 | 566 | 276 | 34 | 1771 | 2648 | الشحن للإسكندرية بيخلف من 3 لـ 5 أيام عمل. ومصاريف الشحن بتكون 75 جنيه |
| eg2 | 3 | 2560 | 221 | 486 | 77 | 1773 | 2558 | الشحن للإسكندرية بيخده من 3 لـ 5 أيام عمل. ومصاريف الشحن بتكون 75 جنيه |
| msa1 | 1 | 1009 | 206 | 407 | 27 | 365 | 1006 | أكيد، بس محتاجة رقم الطلب عشان أشيك عليه. |
| msa1 | 2 | 1589 | 353 | 786 | 72 | 374 | 1586 | أكيد، بس محتاجة رقم الطلب عشان أقدر أساعدك. |
| msa1 | 3 | 2348 | 206 | 418 | 57 | 1663 | 2345 | ممكن تقولّي رقم طلبك (مثلاً NV‑12345) عشان أقدر أشيّك حالة الطلب؟ وبعد | 
voice=female turns=9 e2e_ms p50=2348 p90=3484 max=3484

**Summary against the < 3 s target**

| run | voice | p50 e2e | turns < 3 s | p50 incl. +0.5 s VAD hangover | turns < 3 s incl. VAD |
|---|---|---|---|---|---|
| A | female | 2.62 s | 5/6 | 3.12 s | 3/6 |
| A | male | **13.8 s** | 0/6 | 14.3 s | 0/6 |
| B | female | 2.63 s | 8/9 | 3.13 s | 4/9 |
| B | male | 3.26 s | 4/9 | 3.76 s | 3/9 |
| C | female | 2.35 s | 7/9 | 2.85 s | 5/9 |
| C | male | 1.80 s | 5/9 | 2.30 s | 5/9 |

**Verdict (honest).** With the free services, the median turn now meets the
target. About **half of turns do not**, once the VAD hangover is included.

**Bottleneck.** Measured stage by stage, **TTS first audio** dominates the slow
turns (often 1.7–3.1 s even with hedging, against 0.4 s when the service is
healthy). STT (0.2–0.9 s) and LLM first token (0.26–1.7 s) are smaller but not
negligible. Turns where the model asks to re-check the order number (eg1) have the
slowest LLM step.

**Levers, in order of expected gain (to test in Phase 6):**
1. **Official TTS** (Azure, same voices; already implemented). Expected to remove
   the free endpoint's slow periods. Needs an Azure account (free F0 tier or the
   student offer).
2. Reduce the VAD hangover (500 → 300–350 ms) if it does not cut speakers off,
   measured on human recordings.
3. Shorter first clause: the prompt already asks for a short opening sentence.
   The chunker releases ≥ 6 characters at the first punctuation.
4. Keep `gpt-oss` fallbacks: they avoid long waits on rate limits.

## Real browser, end to end (Phase 5, 2026-11-30)

**Setup.** `frontend/e2e/voice-e2e.cjs`: headless Chromium with a **fake microphone**
fed from a WAV file (synthetic Egyptian clip `eg2`, wrapped in silence by
`scripts/make_fake_mic.sh`). The page runs the real Silero VAD (v5,
`redemptionMs` = 500 ms), sends the utterance over the real WebSocket to the
real server (Groq Whisper, Qwen, edge-tts female voice), and plays the
streamed reply with WebAudio. **Latency is the UI's own reading**: the moment
the first reply sample is scheduled to play, minus (VAD end-of-speech event −
500 ms). It therefore **includes** the VAD hangover. Browser and server are on the
same machine, so a real network adds upload/download time.

| run | end of speech → first sound | VAD-event → first sound | transcript |
|---|---|---|---|
| 1 | **2.40 s** | 1.91 s | الشحن للإسكندرية بيخقد A وبكام؟ |
| 2 | **2.27 s** | 1.77 s | (same) |

Two runs only: this verifies the full browser path works and is measured. It is
not a statistical result. The Whisper error on "بياخد قد إيه" is the same one as in the
STT benchmark, and the agent still answered correctly from context.

**Bugs found only by this test, now fixed with regression tests:** (1) the static
UI mount was registered before the WebSocket router and would have swallowed
every voice connection; (2) a React effect implicitly returned the Promise that
current Chromium's `scrollIntoView` returns. React called it as a cleanup, crashed
and unmounted the app, which closed the WebSocket mid-turn; (3) a send-after-close
error when a client disconnected during a turn.

## Pauses between sentences (2026-12-01)

**Problem reported by a user:** "choppy pauses between sentences".

**Measured cause.** Every clause synthesised by edge-tts carries ~0.2 s of leading
and ~0.95 s of trailing silence (8 clauses, both voices: lead 185–262 ms, tail
904–991 ms). Played back to back, that made ~1.15 s of dead air at every join.
Splitting at every comma also reset intonation more often than needed.

**Fix.** `SilenceTrimmer` trims each clause as it streams: lead silence to 30 ms,
and trailing silence replaced by a natural pause from the punctuation (0.30 s
after a sentence, 0.15 s after a comma). Pauses *inside* a clause are kept.
After the first, fast clause, the chunker now splits only at sentence ends.

**Result on a real 3-sentence reply** (female voice, real edge-tts, same text):

| | pieces | silent gaps ≥ 100 ms | total length |
|---|---|---|---|
| before | 6 | 210, 1162, 1197, 1175, 1152, 1100, 944 ms | 21.2 s |
| after | 4 | 180, 367, 330, 334, 330, 300 ms | 16.1 s |

Trimming the lead silence also makes the first audio of a reply ~0.2 s earlier.
That was not re-measured end to end, to save the free-tier daily budget.
