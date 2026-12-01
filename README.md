# Neurova AI — Arabic AI Voice Agent

Neurova AI is a real-time voice customer-service agent for **Egyptian Arabic and
Modern Standard Arabic**. You talk to it; it listens, understands, answers in
natural spoken Arabic (male or female voice), remembers the conversation,
and can send confirmed emails and Telegram notifications on your behalf.

> **Project status:** Phases 1–5 are implemented: analysis, agent backend,
> Gmail/Telegram integrations, Egyptian male/female voices with streaming
> speech, and the web UI (real browser voice turn measured at 2.3–2.4 s).
> Everything runs on free tiers (Groq + Microsoft neural voices). Measured
> end-to-end latency: median within the 3 s target, but about half of turns are not
> yet ([`docs/benchmarks.md`](docs/benchmarks.md)). Real email/Telegram sends
> await credentials. Phase 6 (evaluation) done on synthetic audio and typed text; human recordings pending. Phase 7 (Docker, Compose, CI, Codespaces) done. Next: Phase 8 (report, demo video).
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
| Frontend | React 19 + TypeScript + Vite; Silero VAD in the browser (`@ricky0123/vad-web`); WebAudio streaming playback |
| Ops | Docker, Docker Compose, pytest, GitHub Actions |

## Screenshots

| Desktop (Arabic, RTL) | Mobile (English) |
|---|---|
| ![Desktop](docs/screenshots/ui-desktop-ar.png) | ![Mobile](docs/screenshots/ui-mobile-en.png) |

## Quick start

**With Docker** (only Docker needed):

```bash
cp .env.example .env                       # set GROQ_API_KEY
docker compose up --build -d
```

Open <http://localhost:8000>. Deployment details, HTTPS and CI: [`docs/deployment.md`](docs/deployment.md).
In **GitHub Codespaces**, the dev container installs everything; put the key in `.env` and run the last line below.

**Without Docker:**


Requirements: Python 3.12–3.14 (tested on 3.12, 3.13 and 3.14), Node 22+, `ffmpeg`, and a free Groq API key.

```bash
cp .env.example .env                       # set GROQ_API_KEY
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements-dev.txt
(cd frontend && npm install && npm run build)
cd backend && uvicorn app.main:app --port 8000
```

Open <http://localhost:8000>, allow the microphone, tap the mic and speak.
The backend serves the built UI from `frontend/dist`.

**UI development with hot reload:** run the backend as above, then
`cd frontend && npm run dev` and open <http://localhost:5173> (Vite proxies
`/api` and `/ws` to port 8000).

Configuration (free Groq key, Gmail, Telegram): [`docs/setup.md`](docs/setup.md).
Measured results: [`docs/benchmarks.md`](docs/benchmarks.md) (latency) and [`docs/evaluation.md`](docs/evaluation.md) (WER, agent quality, capacity).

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
cd .. && PYTHONPATH=backend python evaluation/run_eval.py intent|agent|stt DIR   # evaluation
cd ../frontend && npm test          # frontend unit tests
node e2e/voice-e2e.cjs http://127.0.0.1:8000/ fake_mic.wav .   # real browser voice turn
```

## Sections to be completed in later phases
Demo video · Team credits.
