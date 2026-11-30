# Neurova AI — Measured Benchmarks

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
