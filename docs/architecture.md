# Neurova AI — System Architecture

This document captures the Phase 1 architecture, the technology decisions and
their alternatives, and the plan for meeting and **measuring** the 3-second
latency target. Numbers marked *estimate* are planning assumptions from
vendor documentation and experience. They are **not** measurements. Measured
values will replace them in `docs/benchmarks.md` during Phase 6.

---

## 1. High-level architecture

```
┌──────────────────────────── Browser (React + Vite) ────────────────────────────┐
│  Mic ─► getUserMedia(echoCancellation, noiseSuppression)                        │
│        ─► Silero VAD (ONNX, @ricky0123/vad-web, in-browser)                     │
│             ├─ onSpeechStart while agent speaking ─► BARGE-IN (stop playback,   │
│             │                                         send {"type":"interrupt"})│
│             └─ onSpeechEnd ─► PCM16 16 kHz utterance ─► WebSocket (binary)      │
│  WebAudio player ◄─ PCM16 24 kHz chunks (gapless scheduling) ◄─ WebSocket       │
│  Chat view ◄─ transcript / text deltas / state / latency / confirmation events  │
└────────────────────────────────────┬───────────────────────────────────────────┘
                                     │ WS /ws/conversations/{id}  (JSON + binary)
┌────────────────────────────────────▼───────────────────────────────────────────┐
│ FastAPI (Uvicorn, asyncio)                                                      │
│  api/        REST routes + WS endpoint (thin; no business logic)                │
│  services/   VoicePipeline (per-turn orchestration, cancellation, metrics)      │
│     │                                                                           │
│     ├─► speech/stt   STTProvider  (Groq Whisper | Azure ar-EG | faster-whisper) │
│     ├─► utils/arabic Arabic normalisation (alef/yaa/taa-marbuta, tatweel, …)    │
│     ├─► agents/      LangGraph workflow  ──► Claude (Anthropic SDK, streaming)  │
│     │                   │                     tools: kb_search, save_profile,   │
│     │                   │                     propose_email, propose_telegram,  │
│     │                   │                     escalate_to_human                 │
│     │                   └─► SentenceChunker (splits token stream on ، . ؟ ! …)  │
│     ├─► speech/tts   TTSProvider  (Azure ar-EG Salma/Shakir | ElevenLabs | edge)│
│     ├─► integrations Gmail API / SMTP, Telegram Bot API (confirmation-gated)    │
│     └─► memory/      LangGraph checkpointer + SQLite conversation store         │
│  core/       settings, structured logging w/ PII redaction, auth, rate limit    │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### Why the browser does VAD
Running Silero VAD in the browser does two jobs. It finds the end of speech with no
network round-trip, and it lets the UI stop playback immediately on barge-in.
The server receives one compact utterance (16 kHz PCM16 ≈ 32 KB/s, so a 5 s
request ≈ 160 KB). The server also runs a cheap energy/Silero check. That check
rejects empty or noise-only uploads before they cost an STT call.

### Streaming overlap (the core latency idea)
The stages are pipelined, not run one after another:

```
time ─►
user speaks ███████████│ VAD hangover │
                        upload ▌
                              STT ████
                                  LLM first token ▌ tokens ───────────────────►
                                              first clause ─► TTS ██ ─► 🔊 play
                                                              clause 2 ─► TTS ██ ─► 🔊 (queued)
```

The first audible reply starts as soon as the **first clause** is
synthesised. The rest of the answer keeps streaming behind it.

---

## 2. Conversational agent (LangGraph)

The spec suggests six logical stages. To protect latency, the design keeps
**one LLM call per turn** on the hot path. The other stages are deterministic
nodes that cost milliseconds.

```
            ┌──────────────┐
 START ───► │  preprocess  │  normalise Arabic, detect dialect (heuristic),
            └──────┬───────┘  rule-based intent pre-classification, PII tagging
                   │
         pending action awaiting confirmation?
            ┌──────┴──────────────────────┐
            │ yes                         │ no
   ┌────────▼────────┐           ┌────────▼────────┐
   │ confirm_action  │           │     agent       │◄─────────────┐
   │ (yes/no parse)  │           │ Claude, stream  │              │
   └───┬─────────┬───┘           └───┬────────┬────┘              │
   yes │      no │          tool_use │        │ final text        │
┌──────▼─────┐ ┌─▼──────┐   ┌────────▼─────┐  │                   │
│execute_tool│ │cancel  │   │ tools node   │──┘(read-only tools ──┘
│email/telegr│ └───┬────┘   │ kb_search,   │    loop back)
└──────┬─────┘     │        │ save_profile │
       │           │        │ propose_* ───┼──► sets pending_action → ask user to confirm
       │           │        │ escalate ────┼──► escalation record + Telegram alert to staff
       └─────┬─────┘        └──────────────┘
       ┌─────▼──────┐
       │  validate  │  non-empty, length cap for voice, no leaked secrets/PII,
       └─────┬──────┘  no unsupported promises (e.g. refunds), language check
            END
```

* **Intent classification.** It has two layers:
  1. A **rule/keyword classifier** in `preprocess` (sub-millisecond). It covers
     greetings, confirmations ("أيوه/ابعت/تمام" vs "لا/استنى"), complaint
     markers and escalation keywords. It drives routing and analytics.
  2. The **LLM's tool choice** handles the open-ended intents, inside the same
     call that produces the answer. A separate intent LLM call would add
     roughly 0.4–1 s (*estimate*) per turn for little benefit.

  This trade-off is evaluated in Phase 6. A labelled intent set measures
  rule-layer accuracy and LLM tool-selection accuracy.
* **Human-in-the-loop confirmation.** `propose_email` and `propose_telegram`
  never send anything. They store a `pending_action` in graph state. The agent
  then reads back the recipient and a summary, and asks the user to confirm
  ("أبعت الإيميل ده على …؟"). Only an explicit spoken or clicked confirmation
  routes to `execute_tool`. The REST send endpoints need a one-time
  confirmation token issued by the same flow.
* **Memory.** The LangGraph checkpointer is keyed by `thread_id = conversation_id`.
  It holds the message history plus a `customer_profile` dict (name, email,
  order number, issue) that the agent fills through `save_customer_info` and
  `lookup_order`. A SQLite store keeps transcripts, escalation tickets and an
  outbound-action audit trail for the history UI and API.
* **History management and the model's history-editing check.** On Claude
  Opus 5.5, replayed thinking blocks are bound to the exact conversation
  prefix, so editing or deleting earlier turns would invalidate them.
  Removing *all* earlier thinking blocks is allowed. `preprocess` therefore
  strips thinking blocks from completed turns before every new turn, and only
  then trims the oldest turns. Trimming happens in batches (once history
  exceeds 1.5× `HISTORY_MAX_TURNS`), so the prompt-cache prefix stays stable
  between trims. The system prompt is frozen and contains no per-customer data.
* **Demo company.** The agent serves *Neurova Electronics*, a **fictional**
  Egyptian online electronics store invented for this project.
* **Grounding.** A curated knowledge base (`backend/app/data/knowledge_base.json`)
  sits in the system prompt, so it is **prompt-cached** for lower time-to-first-token
  and cost. The prompt tells the agent to answer only from the KB or the tools,
  to ask a clarifying question when a request is ambiguous, and to escalate
  otherwise. If the KB later grows past a few thousand tokens, `kb_search`
  (BM25 over KB entries) replaces in-prompt inclusion.

---

## 3. Technology choices

Criteria for every choice: Arabic and Egyptian quality, latency, cost,
reliability, integration effort, and licence. Every choice sits behind a
provider interface, so it can be swapped by changing an env var, and the
Phase 6 benchmarks can compare options on the same test set.

### 3.1 Speech-to-text

| Option | Egyptian/MSA quality | Latency | Cost | Notes |
|---|---|---|---|---|
| **Groq – Whisper large-v3(-turbo)** *(primary)* | Whisper large-v3 is strong on MSA and reasonable on Egyptian | Very fast hosted inference (*estimate* 0.3–0.7 s for a 5 s clip) | Low per-hour pricing; free tier for dev | Batch only, no streaming. Not needed because the client sends the full utterance at VAD end |
| Azure Speech `ar-EG` *(benchmark alternative)* | Dedicated Egyptian locale | Real-time streaming recognition | Free tier 5 h/month | Same vendor as TTS. Streaming could hide STT time behind speech |
| OpenAI `gpt-4o-transcribe` | Good | Moderate | Paid | Kept as an option only |
| faster-whisper (local, CTranslate2) *(offline fallback)* | large-v3 good; small/base weak on dialect | CPU-only here (4 vCPU, no GPU): large-v3 is far too slow for <3 s; small int8 feasible but less accurate | Free, MIT | Fallback when no API key or no network |

**Decision.** Groq Whisper is the default. Local faster-whisper is implemented
behind the same `STTProvider` interface. Azure `ar-EG` STT will be added with
the Azure Speech key (Phase 4). The Phase 6 Egyptian
and MSA **WER** results pick the final default. Whisper gets an Arabic
`language="ar"` hint and a short domain prompt (product names), which improves
recognition of brand terms.

### 3.2 LLM

> **Decision changed (budget).** The project has no paid API budget, so the
> default LLM is **Groq's free tier** with `qwen/qwen3.8-27b`, selected by a
> measured comparison of the free models (see `docs/benchmarks.md`). Claude
> remains supported (`LLM_PROVIDER=anthropic`). The free tier's 8,000
> tokens/minute per model is the main constraint. It is mitigated by a shorter
> prompt (about 1,400 tokens per call), a 400-token reply cap, and automatic fallback to
> another model on HTTP 429.


| Option | Arabic/Egyptian quality | Latency | Notes |
|---|---|---|---|
| **Anthropic Claude via official `anthropic` SDK** *(primary)* | Strong Arabic, can write natural Egyptian colloquial | Streaming. Prompt caching cuts time-to-first-token on the large static prefix (persona + KB + tools) | Native tool use with `strict` schemas |
| Groq Llama 3.x 70B | Weaker Egyptian dialect | Very fast | Option if TTFT is the bottleneck |
| Local Arabic LLMs (Jais, ALLaM) | Good Arabic | Needs a GPU, which this environment lacks | Not viable for <3 s here |

**Model.** The model is configurable (`LLM_MODEL`). The default is `claude-opus-5-5`
at `effort: low`, because a voice turn needs a short, fast reply. On that model
thinking cannot be disabled; effort is the lever. Phase 6 benchmarks TTFT
and answer quality for `claude-opus-5-5` against `claude-haiku-5-5` on the same
dialogue set. The default changes only if the numbers support it, and that is
your decision. LangGraph orchestrates the flow, and the nodes call the Anthropic
SDK directly. No OpenAI-compatible shim is used.

> Managed Agents (Anthropic-hosted agent loop) was considered and rejected
> for this product. A real-time voice turn needs a sub-second, in-process
> loop with custom confirmation gating. A hosted session/container adds
> overhead with no matching benefit here.

### 3.3 Text-to-speech

| Option | Egyptian pronunciation | Male + female | Streaming / latency | Cost / licence |
|---|---|---|---|---|
| **Azure Neural TTS `ar-EG`** *(primary)* | **Native Egyptian voices:** `ar-EG-SalmaNeural` (F), `ar-EG-ShakirNeural` (M) | ✅ | Chunked HTTP streaming, raw PCM output | Free tier 0.5 M chars/month, then pay-as-you-go |
| ElevenLabs (Flash v2.5 / Multilingual) *(premium option)* | Very natural. Egyptian accent depends on the chosen library/cloned voice | ✅ (choose two voices) | Low-latency streaming (WS/HTTP) | Paid per character; free tier small |
| edge-tts *(dev fallback, no key)* | Same Azure `ar-EG` voices | ✅ | Streaming | Free but **unofficial** endpoint. Dev/demo fallback only, not production |
| OpenAI TTS | Arabic with non-native accent | ✅ | Streaming | Rejected on Egyptian quality |
| XTTS-v2 / MMS-TTS (open source) | XTTS: Arabic supported; MMS: robotic | XTTS ✅ via cloning | CPU too slow for real time here | XTTS: Coqui non-commercial licence |

**Decision.** Azure `ar-EG` is primary, because it is the only option that offers
genuine Egyptian male and female voices out of the box, and it streams. ElevenLabs
is an optional provider. edge-tts is a keyless developer fallback. Voice
selection lives in a `VoiceCatalog` (voice id → provider + provider voice name
+ gender), independent of agent logic, as §5E requires. Previews are short
cached phrases per voice.

> **Implemented (Phase 4), with no paid budget.** The default provider is
> **edge-tts**, which serves the same Microsoft `ar-EG` neural voices (Salma /
> Shakir) without a key, through an *unofficial* endpoint: acceptable for this
> academic demo, not for production. Azure Speech (official) is implemented
> behind the same interface (`TTS_PROVIDER=azure`). MP3 from edge-tts is
> decoded to 24 kHz PCM16 by `ffmpeg` while it downloads. Measured weaknesses
> of the free endpoint: occasional slow periods for one voice (6–16 s to first
> audio) and occasional failures before any audio. Mitigations: one automatic
> retry when a request fails before audio, and a **hedged request to a
> same-gender backup voice** (`ar-SA-HamedNeural` / `ar-SA-ZariyahNeural`) when
> the primary has produced no audio within `TTS_HEDGE_AFTER_S`. The first voice
> to produce audio wins, and the backup is then kept for the rest of that reply. The
> trade-off is a Saudi accent during the primary voice's slow periods, instead of
> seconds of silence. ElevenLabs was dropped: no free tier sufficient for the demo.

### 3.4 Voice activity detection
**Silero VAD** (MIT licence) runs in the browser via `@ricky0123/vad-web` (ONNX Runtime
Web) for endpointing and barge-in. The server-side Silero ONNX model or the
energy gate rejects silent uploads. Tunables: `positiveSpeechThreshold`,
`redemptionMs` (end-of-speech hangover, about 500 ms to start with; this is a direct
latency/accuracy trade-off measured in Phase 6), and `preSpeechPadMs`.

### 3.5 Integrations
* **Email.** **Gmail API** (OAuth2 refresh token, HTTPS) is primary. SMTP
  (`smtplib` with STARTTLS and a Gmail app password) is an alternative. *Observed in the
  dev container: outbound TCP 587 is blocked while HTTPS works, which is one more
  reason to prefer the Gmail API.* Recipients are validated with
  `email-validator` (syntax + deliverability options). An optional domain
  allow-list applies.
* **Telegram.** Bot API over HTTPS (`httpx`). The bot can message only chat IDs on
  `TELEGRAM_ALLOWED_CHAT_IDS`. The message is length-checked (≤ 4096 chars)
  and HTML-escaped.
* **Authorization for both.** Three layers: the tool only proposes; the user confirms;
  the server re-validates the recipient against allow-lists and the rate limit
  before sending. Every attempt is logged with a redacted recipient.

### 3.6 Platform
* **Backend.** Python 3.12, FastAPI, Pydantic v2, pydantic-settings, Uvicorn, httpx
  (shared `AsyncClient` per provider for connection reuse), LangGraph,
  `anthropic`, aiosqlite.
* **Frontend.** React + TypeScript + Vite. RTL-aware layout and bilingual labels.
* **Ops.** Docker multi-stage images, Docker Compose (backend + frontend/nginx),
  structured JSON logs, `/health` and `/health/ready`, a `/metrics` JSON
  latency summary, pytest (+ pytest-asyncio), and GitHub Actions CI.
* **Report.** LaTeX (`reports/main.tex`) with TikZ diagrams, built with
  `latexmk` in a TeX Live container.

---

## 4. Latency: budget, optimisations, measurement

### 4.1 Definition
**E2E latency = t(first reply audio sample starts playing in the browser) −
t(user actually stopped speaking).** The VAD fires `onSpeechEnd` after a
`redemptionMs` window of silence, so actual end-of-speech is estimated as
`t_vad_end − redemptionMs`. Both numbers are reported, so the hangover cost
stays visible and is not hidden.

### 4.2 Budget (*estimates, to be replaced by measurements*)

| Stage | Budget | Main lever |
|---|---|---|
| VAD end-of-speech hangover | 0.40–0.60 s | `redemptionMs` tuning |
| Upload utterance over WS | 0.02–0.10 s | PCM16 16 kHz mono, persistent WS |
| STT | 0.30–0.70 s | Groq Whisper turbo; or Azure streaming STT (overlaps speech) |
| LLM time-to-first-token | 0.40–1.00 s | Prompt caching, low effort, short history, warm HTTP/2 connection |
| Tokens until first speakable clause | 0.10–0.30 s | Clause chunker on `، . ؟ ! :`; the prompt asks for a short opening clause |
| TTS time-to-first-audio | 0.15–0.40 s | Streaming PCM output, warm connection |
| Client buffering + playback start | 0.03–0.08 s | WebAudio scheduling, no MP3 decode |
| **Total** | **≈ 1.4–3.2 s** | The upper end exceeds the target, so measurement decides which lever to pull |

### 4.3 Optimisations built in from the start
1. Client-side VAD: no server round trip to detect end of speech.
2. One LLM call per turn on the hot path. Intent rules and validation are deterministic.
3. Streaming LLM, then clause chunking, then **concurrent** TTS per clause, with audio
   sent in order. Clause *n+1* is synthesised while clause *n* plays.
4. Prompt caching of the static prefix (tools → system persona → KB).
5. Pooled `httpx.AsyncClient` and SDK clients created once at startup. Providers
   warm up on startup so the first user turn avoids TLS handshakes.
6. Bounded history: the last *N* turns plus a rolling summary.
7. Raw PCM end to end for TTS output, so no encode/decode on the hot path.
8. Cancellation: barge-in cancels the asyncio task tree (LLM stream and TTS
   requests), so no wasted work continues.
9. Short pre-synthesised filler phrases ("ثانية واحدة…") are played **only**
   while a slow tool runs. They are reported separately and never counted as
   "first reply audio" in the E2E metric.

### 4.4 Measurement
* **Server.** A `LatencyTracker` (`app/utils/latency.py`) records monotonic
  timestamps per turn: `audio_received → stt_done → llm_first_token →
  first_clause_ready → tts_first_audio → audio_first_byte_sent → llm_done`.
  The server emits them as a `metrics` WS event and as one structured log line.
* **Client.** It records `t_vad_end` and `t_playback_start`, computes E2E, and
  posts it back (`metrics.client` event). Results are aggregated at `/metrics`.
* **Offline benchmark.** `scripts/benchmark_latency.py` streams recorded WAV
  utterances (Egyptian + MSA test set) over the real WS endpoint N times. It
  reports p50/p90/p99 per stage as a table and CSV in `docs/benchmarks.md`. The
  network location (container vs laptop) is recorded with each run.
* If the target is missed, the report names the bottleneck stage from these
  numbers and the lever tried, with before/after measurements.

---

## 5. Security model (summary)
* All secrets come from the environment (`pydantic-settings`). `.env` is git-ignored, and
  `.env.example` holds placeholders only.
* API-key auth (`X-API-Key` header; WS uses a short-lived token query param).
  CORS is restricted to configured origins.
* Rate limiting per client: turns per minute, plus a separate tighter limit for
  outbound email/Telegram.
* A log redaction filter masks emails, phone numbers, bearer tokens and API-key-like
  strings.
* Tool safety: allow-lists, mandatory confirmation, Pydantic-validated tool
  inputs, and size limits on all user-supplied text and audio.
* External failures map to typed errors and a spoken, polite Arabic fallback
  ("عذرًا، في مشكلة مؤقتة…"). The service stays up.

---

## 6. Repository structure

```
neurova-ai/
├── backend/
│   ├── app/
│   │   ├── main.py               # app factory, lifespan (client warm-up), routers
│   │   ├── api/routes/           # health, conversations, stt, tts, voices, integrations, ws
│   │   ├── agents/               # graph.py, state.py, prompts.py, tools.py, validators.py
│   │   ├── services/             # voice_pipeline.py, conversation_service.py
│   │   ├── speech/stt/           # base.py, groq_whisper.py, azure_stt.py, local_whisper.py
│   │   ├── speech/tts/           # base.py, azure_tts.py, elevenlabs_tts.py, edge_tts.py, voices.py
│   │   ├── speech/vad.py         # server-side silence gate
│   │   ├── integrations/         # gmail.py, smtp.py, telegram.py, authorization.py
│   │   ├── memory/               # checkpointer + SQLite conversation store
│   │   ├── models/               # persistence models
│   │   ├── schemas/              # Pydantic request/response + WS event schemas
│   │   ├── core/                 # config, logging, security, rate limiting, errors
│   │   ├── utils/                # arabic.py, latency.py, text_chunker.py, audio.py
│   │   └── data/knowledge_base.json
│   ├── tests/{unit,integration}/ # `live` marker = real external calls
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/ (React + Vite + TS)
├── evaluation/                   # datasets (wav + reference transcripts), WER & relevance scripts
├── scripts/                      # benchmark_latency.py, record_testset helpers
├── docs/                         # architecture, requirements, roadmap, setup, API, benchmarks, demo script
├── reports/main.tex
├── .env.example  .gitignore  docker-compose.yml  README.md
```
