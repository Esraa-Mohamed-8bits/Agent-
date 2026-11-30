# Neurova AI — Arabic AI Voice Agent

Neurova AI is a real-time voice customer-service agent for **Egyptian Arabic and
Modern Standard Arabic**. You talk to it; it listens, understands, answers in
natural spoken Arabic (male or female voice), remembers the conversation,
and can send confirmed emails and Telegram notifications on your behalf.

> **Project status:** Phases 1–4 are implemented: analysis, agent backend,
> Gmail/Telegram integrations, and Egyptian male/female voices with streaming speech.
> Everything runs on free tiers (Groq + Microsoft neural voices). Measured
> end-to-end latency: median within the 3 s target, but about half of turns are not
> yet ([`docs/benchmarks.md`](docs/benchmarks.md)). Real email/Telegram sends
> await credentials. Next: Phase 5 (web UI).
> See [`docs/roadmap.md`](docs/roadmap.md) for the phase plan and
> [`docs/requirements.md`](docs/requirements.md) for the live requirements checklist.

## Architecture

```
Mic → in-browser Silero VAD → WebSocket → STT (Whisper) → Arabic normalisation
    → LangGraph agent (Claude, streaming, tools) → clause chunker
    → streaming TTS (Azure ar-EG Salma / Shakir) → WebSocket → WebAudio playback
```

Full design, technology comparison and latency plan: [`docs/architecture.md`](docs/architecture.md).

| Layer | Technology |
|---|---|
| Backend | Python, FastAPI, Pydantic v2, Uvicorn, WebSockets |
| Agent | LangGraph + Groq free tier (`qwen/qwen3.8-27b`, measured choice) with tool use; Claude optional |
| STT | Groq Whisper large-v3 (default) · Azure ar-EG · faster-whisper (offline) |
| TTS | Microsoft ar-EG neural voices (Salma ♀ / Shakir ♂) via edge-tts (free, default) or Azure Speech; streamed PCM, hedged to a backup voice |
| VAD | Silero VAD (browser, ONNX) |
| Integrations | Gmail API / SMTP, Telegram Bot API |
| Frontend | React + TypeScript + Vite |
| Ops | Docker, Docker Compose, pytest, GitHub Actions |

## Quick start (backend, current phase)

```bash
cp .env.example .env            # fill in keys as phases progress
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements-dev.txt
cd backend && uvicorn app.main:app --reload
```

Configuration (free Groq key, Gmail, Telegram): [`docs/setup.md`](docs/setup.md).
Measured results: [`docs/benchmarks.md`](docs/benchmarks.md).

Open <http://localhost:8000/docs> for the Swagger UI. `GET /health/ready`
shows which external services are configured. API reference:
[`docs/API.md`](docs/API.md).

The agent serves **Neurova Electronics**, a fictional demo store (policies and
demo orders in `backend/app/data/knowledge_base.json`, e.g. order `NV-10234`).

## Tests

```bash
cd backend
pytest              # unit + SIMULATED tests (scripted LLM/STT, mocked HTTP; no network)
pytest -m live      # real external calls — needs credentials in .env
```

## Sections to be completed in later phases
Configuration guide · Docker deployment ·
Benchmarks (measured) · Screenshots · Demo video · Team credits · License.
