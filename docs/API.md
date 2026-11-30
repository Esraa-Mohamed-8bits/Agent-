# Neurova AI — API Reference

Interactive OpenAPI docs are served at `/docs` (Swagger UI) and `/redoc`.
When `API_KEY` is set, every `/api/...` route needs the header `X-API-Key: <key>`,
and the WebSocket needs `?api_key=<key>`. `/health*` and `/metrics` stay public.

Errors always have the same shape. `message_ar` is safe to show or speak to the end user:

```json
{"error": {"code": "not_found", "detail": "conversation conv_x not found", "message_ar": "مش لاقي البيانات المطلوبة."}}
```

## REST

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness |
| GET | `/health/ready` | Which external services are configured (booleans only) |
| GET | `/metrics` | Rolling per-stage latency summary (count, p50, p90, max in ms) |
| POST | `/api/v1/conversations` | Start a conversation. Body `{"voice": "female"\|"male"}` (optional) |
| GET | `/api/v1/conversations` | Recent conversations (history list) |
| GET | `/api/v1/conversations/{id}` | Transcript, remembered customer profile, pending action |
| PUT | `/api/v1/conversations/{id}/voice` | Change the voice: `{"voice": "male"}` |
| POST | `/api/v1/conversations/{id}/messages` | Text turn: `{"text": "..."}` → `TurnResponse` |
| POST | `/api/v1/conversations/{id}/audio` | Spoken turn: multipart `audio` = 16-bit PCM WAV → `TurnResponse` |
| POST | `/api/v1/conversations/{id}/actions/confirm` | Approve/reject the pending email/Telegram: `{"decision": "yes"\|"no"}` |
| POST | `/api/v1/stt/transcribe` | Transcription only (multipart `audio`) |

`TurnResponse`: `transcript`, `reply`, `clauses` (the speakable chunks in
order), `intent`, `dialect`, `pending_action`, `escalation`,
`customer_profile`, `no_speech`, `errors`, `metrics` (`stt_ms`,
`llm_first_token_ms`, `llm_total_ms`, `first_clause_ms`, `tts_first_audio_ms`,
`server_to_first_audio_ms`).

## WebSocket `/ws/conversations/{id}`

**Client → server**

| Frame | Meaning |
|---|---|
| binary | One complete utterance: PCM16 little-endian, 16 kHz, mono. The browser VAD decides where it ends |
| `{"type":"user_text","text":"..."}` | Typed message |
| `{"type":"interrupt"}` | Barge-in: cancels the running turn (LLM stream included) |
| `{"type":"confirm_action","decision":"yes"\|"no"}` | Button answer to a pending email/Telegram |
| `{"type":"client_metrics", "e2e_ms": 1830, ...}` | Client-measured latency, logged server side |
| `{"type":"ping"}` | Keep-alive → `pong` |

**Server → client** (JSON, in this order within a turn)

`state(processing)` → `transcript` | `no_speech` → `text_delta`* / `clause`* /
`tool_call` / `pending_action` / `escalated` / `action_result` → `final` →
`turn_complete` (intent, dialect, profile, metrics) → `state(idle)`.
On barge-in: `interrupted`, then `state(idle)`. On failure: `error` with `code` + `message_ar`.

Phase 4 adds one binary audio frame sequence per `clause` (PCM16 24 kHz).

Close codes: `4401` unauthorized, `4404` unknown conversation.
