# Agent evaluation — `qwen/qwen3.8-27b` (real Groq calls, text input)

Run at 2026-11-30T22:47:47+00:00. One run per item; automatic checks (see testset.json `_doc`). Rate-limit fallback to other models was enabled, as in production.

| metric | egyptian | msa | all |
|---|---|---|---|
| overall pass | 16/18 (89%) | 12/12 (100%) | 28/30 (93%) |
| facts correct | 13/14 (93%) | 11/11 (100%) | 24/25 (96%) |
| tool selection | 4/4 (100%) | 2/2 (100%) | 6/6 (100%) |

- Tool-required items with the right tool called: 6/6 (100%)
- Items with fact checks passing: 24/25 (96%)
- Forbidden tool calls: 1
- Replies with invented numbers (where checked): 0
- Errors (e.g. all models rate-limited): 0
- Multi-turn context scenarios passed: 3/5 (60%)
- Single-turn items answered only by the primary model: 7/30 (23%); pass rate on those: 6/7 (86%)
- LLM time to first token (ms): median 713, p90 1144

## Failures

- **eg04** عايز أرجع سماعة اشتريتها من أسبوع ولسه مفتحتهاش → تمام، هساعدك في الاسترجاع.
عشان أقدر أعمل الإجراء، محتاجة رقم الطلب اللي بيبدأ بـ NV. — missing [['14', 'اربعتاشر', 'ينفع', 'تقدر', 'ممكن']] (models: qwen/qwen3.8-27b)
- **eg18** ابعتلي تفاصيل طلبي على الإيميل → ممكن تكتبلي إيميلك عشان أجهز لك تفاصيل الطلب؟ — forbidden ['propose_email'] (models: openai/gpt-oss-120b, openai/gpt-oss-120b)
- **mt1** (remembers name and order): أهلاً وسهلاً يا كريم، إزيك؟ إزاي أقدر أساعدك اليوم؟ ⟶ ثانية أشوفلك حالة الطلب... الطلب NV-10234 اتشحن بالفعل، ومتوفر توصيل للجيزة خلال يومين عمل. تحب تعرف أي تفاصيل تانية أو تحتاج مساعدة في شيء معين؟ ⟶ ممكن تأكدلي عنوان الاستلام أو العنوان اللي حُطّ في الطلب؟ ده هيساعدني أتحقق من مكان التوصيل. ⟶ اسمك كريم. (models per turn: [['openai/gpt-oss-120b', 'openai/gpt-oss-120b'], ['openai/gpt-oss-120b', 'openai/gpt-oss-120b'], ['openai/gpt-oss-120b'], ['openai/gpt-oss-120b']])
- **mt4** (follow-up adds details): محتاج أعرف رقم طلبك عشان أقدر أساعدك في عملية الإرجاع. لو عندك الرقم، ممكن تقولهولي؟ ⟶ تمام، عايز رقم الطلب (مثلاً NV-12345) علشان أتحقق من حالة الإرجاع. لو عندك الرقم، قوليه لي. (models per turn: [['openai/gpt-oss-120b'], ['openai/gpt-oss-120b']])
