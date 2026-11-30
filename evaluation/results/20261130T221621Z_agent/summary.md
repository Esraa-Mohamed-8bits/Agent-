# Agent evaluation — `qwen/qwen3.8-27b` (real Groq calls, text input)

Run at 2026-11-30T22:16:21+00:00. One run per item; automatic checks (see testset.json `_doc`). Rate-limit fallback to other models was enabled, as in production.

| metric | egyptian | msa | all |
|---|---|---|---|
| overall pass | 16/18 (89%) | 11/12 (92%) | 27/30 (90%) |
| facts correct | 13/14 (93%) | 10/11 (91%) | 23/25 (92%) |
| tool selection | 3/4 (75%) | 2/2 (100%) | 5/6 (83%) |

- Tool-required items with the right tool called: 5/6 (83%)
- Items with fact checks passing: 23/25 (92%)
- Forbidden tool calls: 0
- Replies with invented numbers (where checked): 0
- Errors (e.g. all models rate-limited): 0
- Multi-turn context scenarios passed: 4/5 (80%)
- LLM time to first token (ms): median 422, p90 830

## Failures

- **eg11** الأوردر NV-10234 وصل فين؟ → تمام، هسأل على حالة الطلب دلوقتي. — missing [['اتشحن', 'شحن']]
- **eg16** الفلوس اتخصمت مني مرتين ومحدش بيرد → أنا آسفة جدًا إنك عانيت من المشكلة دي. هحتاج رقم طلبك عشان أفحص الحالة. — expected tool `escalate_to_human`, called []
- **ms06** أريد معرفة حالة الطلب NV-10891 → تمام، هسألك عن حالة الطلب دلوقتي. حالة طلبك NV-10891: تم تسليم الطلب منذ 5 أيام. لو محتاج أي مساعدة إضافية أو استفسار تاني، قول لي. — missing [['اتسلم', 'تسلم', 'استلام', 'التسليم', 'وصل', 'استلم']]
- **mt5** (email after address given): محتاج تأكيد إيميلك عشان أجهز لك ملخص المكالمة. ممكن تكتب الإيميل اللي تحب تستلم عليه؟ ⟶ تمام، هجهز لك إيميل على mona.test@example.com بملخص المكالمة.
بس محتاجة أعرف تفاصيل المكالمة عشان أكتب الملخص، إيه المشكلة اللي اتكلمنا فيها أو رقم الطلب لو موجود؟
