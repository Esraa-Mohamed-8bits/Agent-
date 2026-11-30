# Neurova AI — Development Roadmap & External Services

## 1. Phases

Each phase ends with the app runnable, tests green, and a commit.

| Phase | Scope | Exit criteria |
|---|---|---|
| **1. Analysis & foundation** | Requirements checklist, architecture, tech choices, latency plan; repo skeleton; FastAPI app factory, settings, PII-redacting JSON logging, health endpoints, Arabic normaliser, latency tracker | `pytest` green; `uvicorn app.main:app` serves `/health` and `/docs` |
| **2. Backend core** | STT providers (Groq, faster-whisper, Azure), server silence gate, Claude client with streaming + prompt caching, LangGraph graph (preprocess → agent → tools → validate), system prompt + KB, session memory + SQLite store, clause chunker, VoicePipeline, WebSocket protocol with cancellation/barge-in, REST endpoints | Text turn and audio turn work end to end through WS; context-retention tests pass; per-stage latency emitted |
| **3. Integrations** | Gmail API + SMTP senders, Telegram sender, allow-lists, confirmation flow (`propose_*` → confirm → execute), audit log, rate limits | Mocked tests pass; **one real email and one real Telegram message sent and logged** (needs your credentials) |
| **4. Voice generation** | Azure ar-EG streaming TTS (Salma/Shakir), ElevenLabs and edge-tts providers, voice catalog, per-session voice, previews, concurrent clause synthesis | Both voices audible; voice persists across turns; TTS first-audio latency measured |
| **5. Frontend** | React UI: branding, mic button, VAD, live states, chat transcript, playback controls, voice selector + preview, confirmation dialog, history sidebar, new conversation, toasts, RTL/bilingual, responsive | Full voice conversation in browser; Playwright smoke test |
| **6. Testing & optimisation** | Record Egyptian + MSA test set, WER, intent accuracy, relevance rubric, context retention, tool success rate, latency benchmark (p50/p90), tune VAD hangover/model/effort, fault-injection tests | `docs/benchmarks.md` with **measured** numbers; bottlenecks documented |
| **7. Deployment** | Dockerfiles, docker-compose, healthchecks, CI workflow, deployment guide | `docker compose up` → working app; CI green |
| **8. Final deliverables** | LaTeX report (23 sections, TikZ diagrams, real results), demo video script, README completion, final requirements verification against the spec PDF | Every row in `docs/requirements.md` ✅ or explicitly justified |

## 2. External services & credentials

| Service | Needed for | Env vars | Required? | Free tier |
|---|---|---|---|---|
| Anthropic API | LLM | `ANTHROPIC_API_KEY` | **Yes** | Pay-as-you-go |
| Groq | STT (Whisper) | `GROQ_API_KEY` | **Yes** (or Azure STT / local fallback) | Yes, generous dev tier |
| Azure AI Speech | TTS ar-EG male/female (+ optional ar-EG STT) | `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION` | **Yes** for production-quality Egyptian voices (edge-tts fallback works without) | F0: 0.5 M TTS chars + 5 h STT / month |
| ElevenLabs | Optional premium TTS | `ELEVENLABS_API_KEY`, voice IDs | Optional | Small |
| Google Cloud (Gmail API) | Sending email | `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET`, `GMAIL_REFRESH_TOKEN`, `GMAIL_SENDER` | **Yes** (or SMTP) | Free |
| SMTP (Gmail app password) | Email alternative | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD` | Alternative to Gmail API | Free |
| Telegram Bot (BotFather) | Notifications | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_ALLOWED_CHAT_IDS`, `TELEGRAM_ESCALATION_CHAT_ID` | **Yes** | Free |

Setup steps for each (Gmail OAuth consent + refresh token script, BotFather,
Azure Speech resource creation) will be documented in `docs/setup.md` in Phase 3/4.

## 3. Risks & mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| E2E latency > 3 s on slow networks | Fails key metric | Per-stage measurement; levers ranked in architecture.md §4; Azure streaming STT; smaller/faster model if quality holds |
| Whisper errors on Egyptian slang/brand names | Wrong answers | Domain prompt, Arabic normalisation, agent asks to confirm critical entities (email, order no.) |
| Spoken email addresses are hard to transcribe | Wrong recipient | Agent spells back the address; UI shows editable confirmation card; validation before send |
| Echo of agent voice triggers VAD (false barge-in) | Interrupted replies | Browser AEC, raised VAD threshold during playback, min speech duration |
| External API outage | Broken turn | Typed errors, retries with backoff on idempotent calls, fallback providers, spoken apology |
| Spec PDF not yet reviewed | Missing requirements | Checklist re-verified against PDF before Phase 8 |
