# Agent evaluation — `openai/gpt-oss-120b` (real Groq calls, text input)

Run at 2026-12-01T01:35:31+00:00. One run per item; automatic checks (see testset.json `_doc`). Rate-limit fallback to other models was enabled, as in production.

| metric | egyptian | msa | all |
|---|---|---|---|
| overall pass | 10/10 (100%) | – | 10/10 (100%) |
| facts correct | 10/10 (100%) | – | 10/10 (100%) |
| tool selection | – | – | – |

- Tool-required items with the right tool called: –
- Items with fact checks passing: 10/10 (100%)
- Forbidden tool calls: 0
- Replies with invented numbers (where checked): 0
- Errors (e.g. all models rate-limited): 0
- Multi-turn context scenarios passed: –
- Replies to Egyptian questions containing MSA words: 1/10 (10%) (words: ['يستغرق'])
- Single-turn items answered only by the primary model: 10/10 (100%); pass rate on those: 10/10 (100%)
- LLM time to first token (ms): median 499, p90 681

## Failures

