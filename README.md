# Sira AI — Arabic AI Voice Agent

Sira AI is a real-time voice customer-service agent for **Egyptian Arabic and
Modern Standard Arabic**. You talk to it; it listens, understands, answers in
natural spoken Arabic (male or female voice), remembers the conversation,
and can send confirmed emails and Telegram notifications on your behalf.

> **Project status:** all eight phases are done. The app runs end to end on free
> services (Groq + Microsoft neural voices), ships as a Docker image, and is tested
> in CI. Measured median voice latency is within the 3 s target, but not every
> turn is ([`docs/benchmarks.md`](docs/benchmarks.md)). **Still open:** real
> email/Telegram sends (need credentials), human recordings and listener ratings
> (tooling ready). Live requirements checklist:
> [`docs/requirements.md`](docs/requirements.md).

> Formerly *Neurova AI*; renamed to **Sira** on 2026-12-01. Order numbers keep the `NV-` prefix, because the recorded evaluation data uses it.

## Live demo

Public deployment: Docker image on Hugging Face Spaces, redeployed from GitHub on every green CI run
([`docs/deployment.md` §9](docs/deployment.md#9-public-website-on-hugging-face-spaces-free-deployed-from-github)).
Link: *add your Space address here (`https://<user>-sira.hf.space`).*

## Main features

- **Real-time voice in Egyptian Arabic and MSA.** In-browser voice detection,
  streaming replies, and barge-in (talk over the agent to interrupt it).
- **Customer service grounded in company data.** Policies, order lookup, complaints,
  clarifying questions; no invented prices or deadlines.
- **Memory** of the caller's name, email, order number and issue within a conversation.
- **Human escalation** with a ticket and a Telegram alert to staff.
- **Email (Gmail API / SMTP) and Telegram**, only after the caller confirms.
- **Male and female native Egyptian voices** (Shakir / Salma) with preview, an
  Egyptian pronunciation lexicon confirmed by listening, and natural pauses.
- **Bilingual, responsive web UI** (Arabic RTL / English) with conversation history and replay.
- **Measured, not assumed:** per-stage latency metrics, an evaluation set and scripts
  for WER, agent quality and latency.

## Architecture

```
Mic → in-browser Silero VAD → WebSocket → STT (Whisper) → Arabic normalisation
    → LangGraph agent (Groq LLM, streaming, tools) → clause chunker
    → streaming TTS (Microsoft ar-EG Salma / Shakir) → WebSocket → WebAudio playback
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

The agent serves **Sira Electronics**, a fictional demo store (policies and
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

## Configuration (environment variables)

All configuration comes from environment variables (or `.env`, never committed).
`.env.example` lists every variable with comments; setup steps for each service
are in [`docs/setup.md`](docs/setup.md).

| Variable | Needed for | Default |
|---|---|---|
| `GROQ_API_KEY` | LLM and speech-to-text (free key) | — (required) |
| `GROQ_LLM_MODEL`, `GROQ_FALLBACK_MODELS` | model and rate-limit fallbacks | `qwen/qwen3.8-27b`; `openai/gpt-oss-120b,openai/gpt-oss-20b` |
| `GROQ_STT_MODEL` | speech recognition model | `whisper-large-v3` |
| `TTS_PROVIDER`, `DEFAULT_VOICE` | voices (`edge` free, `azure` official) | `edge`, `female` |
| `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION` | official Azure voices (optional) | — |
| `EMAIL_PROVIDER`, `GMAIL_*` or `SMTP_*` | sending email | `gmail_api` |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_ALLOWED_CHAT_IDS` | Telegram messages and staff alerts | — |
| `API_KEY` | protect the API and WebSocket (optional) | — |
| `CORS_ORIGINS` | UI on another origin (optional) | localhost dev ports |
| `LLM_PROVIDER`, `ANTHROPIC_API_KEY` | Claude instead of Groq (optional, paid) | `groq` |

`GET /health/ready` shows which services are configured.

## API

REST endpoints, the WebSocket protocol and error format: [`docs/API.md`](docs/API.md).
Interactive Swagger UI at <http://localhost:8000/docs>.

## Evaluation and report

- Measured results: [`docs/evaluation.md`](docs/evaluation.md) (WER, intent, agent
  quality, formal-Arabic and pronunciation work) and [`docs/benchmarks.md`](docs/benchmarks.md) (latency).
- Project report (LaTeX, 23 sections): [`reports/main.tex`](reports/main.tex), built
  PDF [`reports/main.pdf`](reports/main.pdf). Rebuild with `cd reports && latexmk -xelatex main.tex`.
- Deployment and CI: [`docs/deployment.md`](docs/deployment.md).

## Demo video

Script and recording checklist: [`docs/demo_script.md`](docs/demo_script.md) (about 5 minutes,
presented by a team member).
Video link: *to be added after recording.*

## Team

*Team members and roles: to be added by the team.*

## License

Copyright © 2026 Esraa Mohamed. **All rights reserved.** This is proprietary
software: no permission is granted to use, copy, modify or distribute it without
the copyright holder's written permission (see [`LICENSE`](LICENSE)). Third-party
libraries and services keep their own licenses. Sira Electronics is a fictional
company; its policies and orders are invented test data.
