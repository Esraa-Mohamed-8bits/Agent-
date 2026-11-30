# Agent evaluation — `qwen/qwen3.8-27b` (real Groq calls, text input)

Run at 2026-11-30T22:28:56+00:00. One run per item; automatic checks (see testset.json `_doc`). Rate-limit fallback to other models was enabled, as in production.

| metric | egyptian | msa | all |
|---|---|---|---|
| overall pass | 16/18 (89%) | 11/12 (92%) | 27/30 (90%) |
| facts correct | 14/14 (100%) | 11/11 (100%) | 25/25 (100%) |
| tool selection | 3/4 (75%) | 1/2 (50%) | 4/6 (67%) |

- Tool-required items with the right tool called: 4/6 (67%)
- Items with fact checks passing: 25/25 (100%)
- Forbidden tool calls: 0
- Replies with invented numbers (where checked): 1
- Errors (e.g. all models rate-limited): 0
- Multi-turn context scenarios passed: 2/5 (40%)
- LLM time to first token (ms): median 392, p90 844

## Failures

- **eg16** الفلوس اتخصمت مني مرتين ومحدش بيرد → معلش على الإزعاج، خليني أساعدك بسرعة. ممكن تديني رقم طلبك (NV‑xxxxx) أو الإيميل اللي استخدمته في الشراء عشان أتحقق من العملية؟ — expected tool `escalate_to_human`, called []
- **eg17** عندكم آيفون سبعتاشر برو بكام؟ → معلش، مش متوفر عندنا سعر الآيفون 17 برو في قاعدة البيانات. تحبني أحولك لموظف يقدر يساعدك في التفاصيل؟ — invented numbers ['17']
- **ms10** أريد تقديم شكوى بخصوص مندوب التوصيل → معذرة على التجربة غير المرضية مع المندوب. هحول شكواك لموظف مختص وهيتواصل معاك قريبًا. — expected tool `escalate_to_human`, called []
- **mt1** (remembers name and order): أهلًا كريم، أنا نيورا من نيوروفا للإلكترونيات. إزاي أقدر أساعدك النهاردة؟ ⟶ شكرًا يا كريم، طلبك NV-10234 شُحن بالفعل. تحب تعرف حاجة معينة عن الطلب؟ ⟶ طلبك اتشحن وموعد الوصول المتوقع خلال يومين عمل. ⟶ ما هو اسمك الكامل؟
- **mt2** (cancel with confirmation): ثانية أشوفلك. حاضر، طلبك NV-10567 لسه قيد التجهيز ، وهيتم شحنه خلال 24 ساعة. لو محتاج أي مساعدة تانية قول لي. ⟶ أكيد، بما إن الطلب لسه قيد التجهيز تقدر تلغيه مجانًا. عايزاني أجهز الإلغاء؟ ⟶ عايز تأكيد تأكيدك على إلغاء الطلب NV-​​​​​​​​​​​​​​​​​​​​​​​​​​​​​​​​​​​​ ؟ يرجى الرد بـ "نعم" أو   ​  ​  ​  ​  ​  ​



نعم محتاج تأكيدك إنك فعلاً عايز تلغي الطلب NV-10567. هل تؤكد الإلغاء؟
- **mt4** (follow-up adds details): أهلًا بيك، أنا نيورا من نيوروفا. عشان أقدر أساعدك في الاسترجاع، قولي رقم الطلب اللي يبدأ بـ NV. ⟶ تمام، لو سمحت إديني رقم الطلب (NV‑xxxxx) عشان أتحقق من حالته وأكمل لك إجراءات الاسترجاع.
