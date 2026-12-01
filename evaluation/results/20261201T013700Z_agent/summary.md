# Agent evaluation — `openai/gpt-oss-120b` (real Groq calls, text input)

Run at 2026-12-01T01:37:00+00:00. One run per item; automatic checks (see testset.json `_doc`). Rate-limit fallback to other models was enabled, as in production.

| metric | egyptian | msa | all |
|---|---|---|---|
| overall pass | 8/10 (80%) | – | 8/10 (80%) |
| facts correct | 8/10 (80%) | – | 8/10 (80%) |
| tool selection | – | – | – |

- Tool-required items with the right tool called: –
- Items with fact checks passing: 8/10 (80%)
- Forbidden tool calls: 0
- Replies with invented numbers (where checked): 0
- Errors (e.g. all models rate-limited): 2
- Multi-turn context scenarios passed: –
- Replies to Egyptian questions containing MSA words: 1/10 (10%) (words: ['اذا'])
- Single-turn items answered only by the primary model: 8/10 (80%); pass rate on those: 8/8 (100%)
- LLM time to first token (ms): median 641, p90 766

## Failures

- **eg03** لو طلبت بتلات آلاف وخمسمية جنيه هدفع شحن؟ → الخدمة عليها ضغط دلوقتي، ممكن تحاول تاني بعد دقيقة؟ — missing [['مجان', 'ببلاش', 'مش هتدفع', 'مفيش مصاريف', 'من غير مصاريف']]; errors ['external_service_error'] (models: )
- **eg07** الضمان على اللابتوب كام سنة؟ → الخدمة عليها ضغط دلوقتي، ممكن تحاول تاني بعد دقيقة؟ — missing [['سنه']]; errors ['external_service_error'] (models: )
