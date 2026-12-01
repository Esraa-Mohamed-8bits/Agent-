# Sira AI — Deployment (Phase 7)

One container serves everything: the REST API, the voice WebSocket and the
built React UI, all on port 8000 and the same origin. The browser therefore needs no
CORS exception, and the microphone works on any HTTPS host.

## 1. Docker Compose (recommended)

```bash
cp .env.example .env          # set GROQ_API_KEY (free); email/Telegram optional
docker compose up --build -d
```

Open <http://localhost:8000>. `docker compose ps` shows `healthy` after about 20 s.
Change the host port with `SIRA_PORT=9000 docker compose up -d`.

| What | Where |
|---|---|
| Configuration and secrets | `.env`, read at **run time** only; never copied into the image (`.dockerignore`) |
| Conversations, escalations, action log | named volume `sira-data` → `/app/data` (survives restarts and rebuilds) |
| Health | `GET /health` (liveness, used by the Docker `HEALTHCHECK`) · `GET /health/ready` (which services are configured) |
| Logs | JSON lines on stdout (`docker compose logs -f`); secrets are redacted |

Back up the data: `docker run --rm -v agent-_sira-data:/d -v "$PWD":/b busybox tar czf /b/sira-data.tgz -C /d .`
(the volume name is prefixed with the compose project name; see `docker volume ls`).

## 2. Plain Docker

```bash
docker build -t sira-ai .
docker run -d --name sira --env-file .env -p 8000:8000 -v sira-data:/app/data sira-ai
```

## 3. The image

`Dockerfile` has two stages:

1. **frontend**: `node:22-bookworm-slim` runs `npm ci` and `npm run build`. The build
   also copies the Silero VAD model, the ONNX Runtime WASM files and the
   evaluation sentences for `/recorder.html`.
2. **runtime**: `python:3.12-slim-bookworm`, plus `ffmpeg` (the free TTS voice
   streams MP3, which is converted to PCM), the backend's runtime requirements only
   (no test tools), and the built UI.

It runs as a non-root user (uid 10001). Secrets are never build arguments or
image layers.

## 4. HTTPS (needed for the microphone)

Browsers allow the microphone only on `https://` or `localhost`. In production,
put a TLS reverse proxy in front of port 8000 that forwards WebSocket upgrades.
Example (Caddy, automatic certificates):

```
voice.example.com {
    reverse_proxy 127.0.0.1:8000
}
```

Uvicorn runs with `--proxy-headers`, so the client address used for rate limiting
comes from the proxy's `X-Forwarded-For`. Set `API_KEY` in `.env` to require the
`X-API-Key` header, and set `CORS_ORIGINS` if a UI on another origin calls the API.
In GitHub Codespaces, the forwarded port is already HTTPS.

## 5. GitHub Codespaces

`.devcontainer/devcontainer.json` installs Python 3.12, Node 22, ffmpeg and all
dependencies, builds the UI and creates `.env` from `.env.example`. After the
Codespace opens, put `GROQ_API_KEY` in `.env` (or add it as a Codespaces secret)
and run:

```bash
cd backend && uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## 6. Continuous integration

`.github/workflows/ci.yml` runs on every push and pull request:

| job | steps |
|---|---|
| Backend (Python 3.12 and 3.13) | `ruff check`, `ruff format --check`, `pytest` (simulated tests only; CI has no secrets) |
| Frontend | `npm ci`, type check, unit tests, production build |
| Docker image | builds the real `Dockerfile`, starts it **without credentials**, and checks `/health`, the UI, `/recorder.html`, the VAD model, ffmpeg and the Docker health status |

Tests marked `live` (real Groq, Gmail and Telegram calls) never run in CI; run them
locally with your keys (`pytest -m live`).

## 7. What was verified (2026-12-01)

In the development container, an image built from this Dockerfile was checked as
follows: `/health` ok, `/health/ready` correct with and without keys (`degraded`
without), UI, `/recorder.html` and the VAD model served, a real voice preview
synthesised inside the container (356 KB WAV in 0.64 s, so edge-tts and ffmpeg
work), the WebSocket handshake (`ready` event), the Docker health status
`healthy`, the process running as uid 10001, conversations kept across a
container restart (volume), no `.env`, credential or database files in the image,
and `docker compose up` healthy.

**Not verified here:** the development container's network blocks the Debian
package mirror and Docker Hub. The local test build therefore pulled the same base
images through Google's Docker Hub mirror and substituted a static ffmpeg for the
`apt-get install ffmpeg` line. The unmodified Dockerfile, including that line, is
built and smoke-tested by the CI `Docker image` job on GitHub's runners; its first
run passed (all four jobs green, Docker job 1 min 20 s). No full
voice turn (STT + LLM) was run against the container, to save the shared free
Groq daily budget. The same code path is covered by the latency benchmarks
(`docs/benchmarks.md`).

## 8. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Port 8000 does not answer; `docker compose ps` shows the container restarting; the logs show `PermissionError: [Errno 13] Permission denied: 'data'` | Fixed on 2026-12-01. A `.env` copied from `.env.example` set a relative `DATABASE_PATH` that overrode the image's path, so the app could not create its database. Run `git pull`, then `docker compose up --build -d`. CI now starts the image with `.env.example` to keep this from coming back. |
| `Bind for 0.0.0.0:8000 failed: port is already allocated` | Something else uses port 8000, often `uvicorn` started by hand in the same Codespace. Stop it (Ctrl+C in its terminal), or use another port: `SIRA_PORT=8080 docker compose up -d`. |
| Opening `http://localhost:8000` from your own computer does nothing (Codespaces) | The app runs inside the Codespace. Open it from the **Ports** tab (the forwarded `https://…-8000.app.github.dev` address). That address is HTTPS, so the microphone works. |
| The page loads but Sira never answers | No `GROQ_API_KEY` in `.env`. `GET /health/ready` shows `"llm": false`. Add the key and run `docker compose up -d` again. |
| Anything else | `docker compose logs --tail 50` shows the error. |

## 9. Public website on Hugging Face Spaces (free, deployed from GitHub)

GitHub Pages cannot run this app: it only hosts static files, and Sira needs a
server (FastAPI, the voice WebSocket, ffmpeg and your secret keys). A **Docker
Space** on Hugging Face runs the same image for free and gives it a public HTTPS
address (which the microphone needs). It has 2 vCPU and 16 GB RAM, and no card is
required. The workflow `.github/workflows/deploy-huggingface.yml` redeploys the
Space automatically every time CI passes on `main`.

**One-time setup**
1. Create an account at <https://huggingface.co/join>.
2. **New Space** (<https://huggingface.co/new-space>): name `sira`, SDK **Docker**,
   template **Blank**, hardware **CPU basic (free)**, visibility **Public** → Create.
3. **Access token**: <https://huggingface.co/settings/tokens> → **Create new token** →
   type **Write** → copy it (`hf_…`).
4. In **GitHub** → the repository → **Settings → Secrets and variables → Actions**:
   - tab **Secrets** → New repository secret: name `HF_TOKEN`, value the token;
   - tab **Variables** → New repository variable: name `HF_SPACE`, value
     `your-hf-username/sira`.
5. In the **Space** → **Settings → Variables and secrets**, add as **Secrets**:
   `GROQ_API_KEY`, and if used `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET`,
   `GMAIL_REFRESH_TOKEN`, `TELEGRAM_BOT_TOKEN`. Add as **Variables**:
   | name | value |
   |---|---|
   | `PUBLIC_DEPLOYMENT` | `true` |
   | `RATE_LIMIT_TURNS_PER_MINUTE` | `8` |
   | `EMAIL_PROVIDER` | `gmail_api` |
   | `GMAIL_SENDER` | your Gmail |
   | `EMAIL_ALLOWED_DOMAINS` | your own addresses, e.g. `me@gmail.com,teammate@gmail.com` |
   | `TELEGRAM_ALLOWED_CHAT_IDS`, `TELEGRAM_CUSTOMER_CHAT_ID`, `TELEGRAM_ESCALATION_CHAT_ID` | as in your `.env` |
6. Deploy: GitHub → **Actions** → **Deploy to Hugging Face Spaces** → **Run workflow**
   (later pushes deploy automatically). The Space shows *Building* for a few
   minutes, then *Running*.
7. Share the direct address **`https://your-hf-username-sira.hf.space`** (it opens the app
   full-page; the huggingface.co/spaces/… page shows it in a frame).

**What a public site changes (and how it is handled)**
| Risk | Handling |
|---|---|
| Visitors seeing each other's conversations | Each browser gets a random id; the history list and transcripts are limited to that browser (always on). |
| Escalation tickets (customer details) | `PUBLIC_DEPLOYMENT=true` hides `/api/v1/escalations`; staff get the alerts on Telegram. |
| Strangers using your Gmail to mail anyone | `EMAIL_ALLOWED_DOMAINS` with exact addresses: Sira can only email those. |
| Telegram spam | Messages only go to your allow-listed chats; outbound limit per hour. |
| Your free Groq quota (shared by all visitors, 200k tokens/day per model) | Per-visitor turn limit (`RATE_LIMIT_TURNS_PER_MINUTE`); when the default model's daily budget is used up, the fallback models answer. |

**Good to know**
- Free Spaces **sleep after 48 hours** without visitors; the next visit wakes them
  (about a minute).
- Storage is **not persistent** on the free tier: conversation history resets
  when the Space restarts. That is fine for a demo.
- The Gmail refresh token expires after **7 days** while your Google app is in
  *Testing*. In Google Cloud → **Audience** → **Publish app** ("In production") to stop
  that. Only you sign in, so Google's verification is not needed for your own
  account.
- The free voice service (edge-tts) is unofficial. If voices fail on the Space,
  set `TTS_PROVIDER=azure` with an Azure Speech key (same voices).
- Logs: Space → **Logs** tab (build and container output).
