# Neurova AI — Requirements Analysis & Checklist

> **Source of truth.** Derived from the *Master Prompt* (sections 1–18) and
> re-verified against the course specification PDF (deltas in §5). Final
> verification pass: Phase 8, 2026-12-01; every status below names its evidence.

Status legend: ⬜ not started · 🟨 in progress · ✅ done & verified by a test or measurement · ⚠️ blocked (reason given)

## 1. Functional requirements

| ID | Requirement | Source | Phase | Verification method | Status |
|----|-------------|--------|-------|---------------------|--------|
| F-01 | Capture microphone audio in the browser | §5A | 5 | Manual + Playwright (fake media device) | ✅ live (browser mic via getUserMedia with echo cancellation; real-browser E2E test) |
| F-02 | Detect start/end of speech (VAD) | §5A, §3 | 2/5 | Unit test on WAV fixtures (speech vs silence) | ✅ (Silero VAD v5 in the browser + server silence gate) |
| F-03 | Transcribe spoken Arabic (STT) | §5A | 2 | WER on recorded test set | ✅ measured (Groq Whisper large-v3; synthetic-set WER in docs/evaluation.md; human set pending) |
| F-04 | Support Egyptian Arabic dialect | §2, §5A | 2/6 | Egyptian subset WER + dialect text cases | 🟨 measured on synthetic Egyptian audio (corpus WER 0.25 w/o order numbers); human recordings pending |
| F-05 | Support Modern Standard Arabic (MSA) | §2 | 2/6 | MSA subset WER + response-style tests | ✅ measured on synthetic MSA audio (corpus WER 0.03–0.05 w/o order numbers); human pending |
| F-06 | Generate relevant Arabic responses (LLM) | §2, §5B | 2 | Relevance rubric on scripted dialogues | ✅ live (Groq Qwen through the full workflow; docs/benchmarks.md) |
| F-07 | Convert responses to spoken Arabic (TTS) | §2 | 4 | Audio produced, duration > 0, MOS listening sheet | ✅ live (edge-tts ar-EG voices; Whisper round-trip and latency in docs/benchmarks.md) |
| F-08 | Male **and** female Arabic voices, selectable | §5E | 4 | API test per voice + preview endpoint | ✅ (female Salma / male Shakir, ar-EG; selectable per conversation) |
| F-09 | Voice persists for whole session; changeable | §5E | 4/5 | Session test: set voice → N turns → same voice | ✅ (tested: same voice across turns; change applies from the next turn) |
| F-10 | Voice preview | §5E | 4 | `GET /api/v1/voices/{id}/preview` returns audio | ✅ (`GET /api/v1/voices/{id}/preview`, cached) |
| F-11 | Follow-up questions / multi-turn context | §5A, §5B | 2 | Context-retention test suite | ✅ live (memory turn passed on Qwen) + simulated tests |
| F-12 | Barge-in: user can interrupt the agent while it speaks | §5A | 2/5 | WS test: `interrupt` cancels pipeline, no further audio | ✅ (browser VAD detects speech during playback → stops audio + WS `interrupt`; server cancels LLM + TTS) |
| F-13 | Show recognised text + AI response text in UI | §5A, §7 | 5 | UI test | ✅ (transcript and streamed reply text in chat bubbles) |
| F-14 | UI state indicators: listening / processing / speaking / error | §5A, §7 | 5 | UI test | ✅ (status line + animated mic ring: listening / speaking / thinking / Neura speaking / offline) |
| F-15 | Customer-service behaviour: FAQ, problem identification, solutions, complaints, clarifying questions | §5B | 2 | Scripted dialogue evaluation | ✅ (28/30 scripted customer-service checks, docs/evaluation.md) |
| F-16 | No hallucination: answers grounded in knowledge base, says "I don't know" otherwise | §5B | 2/6 | Out-of-KB question tests | ✅ (0 invented numbers / prices across runs; false action claims now auto-corrected) |
| F-17 | Escalation to human for complex/sensitive issues | §5B, §6 | 2 | Escalation test cases + escalation record created | ✅ (ticket stored + Telegram staff alert in background; mocked tests; live alert pending bot token) |
| F-18 | Structured system prompt (persona, style, limits); default friendly Egyptian Arabic, MSA on request | §5B | 2 | Prompt file reviewed + style tests | ✅ (`app/agents/prompts.py`) |
| F-19 | Intent classification | §6 | 2 | Labelled intent test set, accuracy | ✅ rule layer 28/30; LLM tool selection 6/6 in run C |
| F-20 | Send emails: confirmations, notifications, summaries | §5C | 3 | Mocked unit tests + **real** send test (marked) | 🟨 (Gmail API + SMTP senders, mocked tests; real send pending your Gmail credentials) |
| F-21 | Email recipient validation | §5C | 3 | Unit tests | ✅ (email-validator in tool input validation) |
| F-22 | User confirmation before any external email | §5C | 3 | Agent test: no send without confirm | ✅ simulated (propose → confirm flow; no send without yes) |
| F-23 | Telegram notifications / updates / summaries via Bot API | §5D | 3 | Mocked tests + **real** send test (marked) | 🟨 (Bot API sender, mocked tests; real send pending your bot token) |
| F-24 | Telegram authorization before sending (allow-listed chats + user confirmation) | §5D | 3 | Unit tests | ✅ (chat allow-list + customer confirmation + rate limit) |
| F-25 | Response validation step | §6 | 2 | Unit tests on validator rules | ✅ (`app/agents/validators.py`) |
| F-26 | Session memory: remembers name, email, order number etc. within a conversation | §5B, §6 | 2 | Context-retention tests | ✅ simulated (`save_customer_info` → profile in graph state) |
| F-27 | New-conversation button; conversation history list | §7 | 5 | UI + API tests | ✅ (new-conversation button, history sidebar/drawer) |
| F-28 | Neurova AI branding, responsive, Arabic/English labels, RTL | §7 | 5 | Visual check at desktop + 375px | ✅ (Arabic RTL default + English toggle; desktop and 375 px verified, no horizontal scroll) |
| F-29 | Audio playback controls (replay a response) | §7 | 5 | UI test | ✅ (per-reply replay, stop button) |
| F-30 | Error and success notifications in UI | §7 | 5 | UI test | ✅ (toasts for errors, escalations, TTS fallback, confirmations) |

## 2. Backend API requirements (§8)

| ID | Endpoint / capability | Status |
|----|-----------------------|--------|
| A-01 | `GET /health` (liveness) + `GET /health/ready` (dependency readiness) | ✅ (liveness/readiness skeleton, Phase 1) |
| A-02 | `POST /api/v1/conversations` start conversation | ✅ |
| A-03 | `POST /api/v1/conversations/{id}/audio` full audio turn (non-streaming fallback) | ✅ |
| A-04 | `POST /api/v1/stt/transcribe` | ✅ |
| A-05 | `POST /api/v1/conversations/{id}/messages` text → AI response | ✅ |
| A-06 | `POST /api/v1/tts/synthesize` | ✅ (`POST /api/v1/tts/synthesize` → WAV) |
| A-07 | `GET /api/v1/voices`, `PUT /api/v1/conversations/{id}/voice`, preview | ✅ (catalog, per-conversation voice, preview) |
| A-08 | `POST /api/v1/integrations/email/send` (requires confirmation token) | ✅ (operator endpoint; disabled unless API_KEY set) |
| A-09 | `POST /api/v1/integrations/telegram/send` | ✅ (operator endpoint; disabled unless API_KEY set) |
| A-10 | `GET /api/v1/conversations`, `GET /api/v1/conversations/{id}` history | ✅ |
| A-11 | `WS /ws/conversations/{id}` real-time voice channel | ✅ (text, audio in; text events + binary PCM16 audio out; interrupt; confirm) |
| A-12 | Pydantic schemas, validation, correct status codes, exception handlers | ✅ |
| A-13 | API-key authentication | ✅ (X-API-Key / WS `api_key`) |
| A-14 | Structured JSON logging with PII redaction | ✅ (Phase 1) |
| A-15 | OpenAPI / Swagger docs | ✅ (`/docs`) |
| A-16 | Business logic separated from routes (services layer) | ✅ |

## 3. Non-functional requirements

| ID | Requirement | Target / measure | Status |
|----|-------------|------------------|--------|
| N-01 | End-of-speech → first audio of reply | **< 3.0 s** p50 under normal conditions; p90 reported too | 🟨 p50 **met** (Phase 6: 2.02 s, 2.52 s incl. VAD; real browser 2.27–2.40 s), p90 3.21 s: **not met for every turn**; bottleneck = free TTS (docs/evaluation.md §5b) |
| N-02 | Per-stage latency instrumentation | STT, LLM first token, LLM full, TTS first audio, E2E | ✅ tracker implemented (Phase 1) |
| N-03 | Streaming LLM and TTS; async I/O; connection reuse | Code review + traces | ✅ (streamed LLM → clause chunker → streamed TTS; 120 s keep-alive measured, docs/evaluation.md §5) |
| N-04 | Secrets only via env vars; `.env.example`; no secrets in git | `.gitignore`, secret scan | ✅ (Phase 1) |
| N-05 | Rate limiting | 429 on abuse | ✅ (per-client turn limit; outbound limit in Phase 3) |
| N-06 | Logs never contain raw credentials, emails or phone numbers | Redaction unit tests | ✅ (Phase 1) |
| N-07 | Graceful handling of external service failures (STT/LLM/TTS/email/Telegram) | Fault-injection tests | 🟨 (LLM/STT/action failures → spoken Arabic apology; tested) |
| N-08 | Docker + Docker Compose deployment | `docker compose up` smoke test | ✅ (Phase 7; docs/deployment.md §7; CI builds and smoke-tests the image) |
| N-09 | Automated tests; simulated vs real integration tests clearly separated | `pytest -m "not live"` vs `pytest -m live` | ✅ (214 simulated tests in CI; live tests for Groq STT, Claude, Gmail/SMTP and Telegram, skipped without credentials) |
| N-10 | App runnable at every phase | CI smoke test | ✅ (CI builds and smoke-tests the Docker image on every push) |

## 4. Deliverables

| ID | Deliverable | Status |
|----|-------------|--------|
| D-01 | GitHub repo, professional README (all sections in §15) | ✅ all §15 sections present; team names and video link to be filled in by the team |
| D-02 | `docs/architecture.md`, `docs/setup.md`, `docs/API.md` | ✅ (+ deployment, evaluation, benchmarks, demo script) |
| D-03 | LaTeX report `reports/main.tex` with all 23 sections in §13 | ✅ 23 sections, TikZ diagrams, measured results only; builds with XeLaTeX (`reports/main.pdf`); title-page names to be filled in |
| D-04 | Demo video script (2–7 min) with recording sequence | ✅ script (`docs/demo_script.md`, ~5 min, all 9 §14 items); 🟨 recording by a team member pending |
| D-05 | Evaluation results: WER, relevance, latency, TTS quality, tool success rate, context retention — **real measurements only** | 🟨 (all measured on synthetic audio / typed text; human recordings + MOS pending, tooling ready) |

## 5. Spec deltas

Reviewed against the course specification PDF (8 pages). No conflicts with this checklist. Additions:

* Deliverable D-04: the demo video must be presented by **at least one team member**.
* Deliverable D-01: the repository must contain **all project files, source code and relevant resources**.
* Latency target restated as a *critical requirement*: actual latency must be measured and reported.
* CrewAI is listed as an allowed (not required) tool; the design uses LangGraph (see architecture.md §2).

## 6. Final verification summary (Phase 8)

Open items, each needing something only the team can provide:

1. **Real email and Telegram sends** (F-20, F-23): configure credentials, then
   `LIVE_EMAIL_TO=… pytest -m live -k email` and `pytest -m live -k telegram`.
2. **Human evaluation** (F-04, D-05): recordings via `/recorder.html` (≥ 4 speakers)
   and MOS ratings (≥ 5 raters); protocol in docs/evaluation.md §6.
3. **Latency for every turn** (N-01): the median meets the target; the tail needs
   the official Azure voices (implemented, needs an account).
4. **Recording the demo video** (D-04) and filling in team names (README, report title page).
