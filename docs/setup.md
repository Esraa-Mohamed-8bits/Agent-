# Sira AI — Setup & Configuration

Everything runs on **free tiers**. You need one Groq key, plus a Gmail account
and a Telegram bot for Phase 3. Never commit `.env`, and never paste keys
into chats or issues.

## 1. Run locally

```bash
cp .env.example .env
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements-dev.txt
cd backend && uvicorn app.main:app --reload
```

With Docker instead: `docker compose up --build -d` (see [deployment.md](deployment.md), which also covers HTTPS, CI and GitHub Codespaces).

`GET http://localhost:8000/health/ready` shows which services are configured.
`GET /api/v1/integrations/status` shows email and Telegram.

## 2. Groq: LLM + speech-to-text (free)

1. Sign up at console.groq.com and create an API key.
2. Set `GROQ_API_KEY=...` in `.env`.

The default LLM is `qwen/qwen3.8-27b`, chosen by measurement (see
`docs/benchmarks.md`). The free tier allows **8,000 tokens per minute per
model**, and one agent call costs about 1,400 prompt tokens. On a rate limit,
the agent moves to the next model in `GROQ_FALLBACK_MODELS`, because each model has
its own budget.

> **claude.ai cloud environment:** Groq's key can be stored as a *network
> secret* for `api.groq.com`; the proxy injects it. Set
> `GROQ_API_KEY=proxy-injected` so the client sends the header for the proxy to
> replace.

## 3. Email: Gmail API (recommended)

The Gmail API works over HTTPS, so it also works where outbound SMTP is blocked.

1. Go to <https://console.cloud.google.com/> and create a project.
2. **APIs & Services → Library**: enable **Gmail API**.
3. **OAuth consent screen**: choose *External*, keep it in *Testing*, and add
   your own Gmail address as a **test user**.
4. **Credentials → Create credentials → OAuth client ID → Desktop app**.
   Note the client ID and client secret.
5. On **your own computer**, run:
   ```bash
   python scripts/gmail_oauth.py CLIENT_ID CLIENT_SECRET
   ```
   Sign in with the test user and allow "Send email on your behalf". The script
   prints `GMAIL_REFRESH_TOKEN=...`.
6. In `.env`:
   ```
   EMAIL_PROVIDER=gmail_api
   GMAIL_CLIENT_ID=...
   GMAIL_CLIENT_SECRET=...
   GMAIL_REFRESH_TOKEN=...
   GMAIL_SENDER=your.address@gmail.com
   ```

The scope is `gmail.send` only: the app can send, but cannot read your mailbox.
While the consent screen is in *Testing*, Google expires refresh tokens after
7 days. Re-run step 5 if sending starts failing with "refresh token rejected".

**SMTP alternative** (when port 587 is reachable, e.g. on your laptop): enable
2-Step Verification on the Google account, create an **App password**, then set
`EMAIL_PROVIDER=smtp`, `SMTP_USERNAME=you@gmail.com`, `SMTP_PASSWORD=<app password>`.

## 4. Telegram bot

1. In Telegram, open **@BotFather** → `/newbot` → copy the token.
2. Send your new bot a message (e.g. `/start`). For staff alerts, create a group,
   add the bot, and send a message there.
3. Find the chat IDs:
   ```bash
   TELEGRAM_BOT_TOKEN=... python scripts/telegram_chat_id.py
   ```
4. In `.env`:
   ```
   TELEGRAM_BOT_TOKEN=...
   TELEGRAM_ALLOWED_CHAT_IDS=111111111          # chats the bot may message
   TELEGRAM_CUSTOMER_CHAT_ID=111111111          # the demo "customer" chat
   TELEGRAM_ESCALATION_CHAT_ID=-100222222222    # staff group for escalation alerts
   ```

## 4b. Email or Telegram "not working": checklist

1. Open `/api/v1/integrations/status`. `missing` lists the exact variable names that
   are still empty (values are never shown). Both `email` and `telegram` must be `true`.
2. **Docker:** after editing `.env`, run `docker compose up -d`. This recreates the
   container; `docker compose restart` does **not** re-read `.env`.
3. **Gmail:** run `scripts/gmail_oauth.py` on your own computer, not in Codespaces (it
   needs a local browser). The refresh token expires after 7 days while the consent
   screen is in *Testing*.
4. **SMTP instead of Gmail:** set `EMAIL_PROVIDER=smtp` as well. `missing` tells you
   if SMTP credentials are set but the Gmail API is still selected.
5. **Telegram:** each chat must have sent the bot a message (`/start`) first; bots
   cannot start conversations. The chat id must be in `TELEGRAM_ALLOWED_CHAT_IDS`.
6. **Real send test:** `cd backend && LIVE_EMAIL_TO=you@example.com pytest -m live -k "email or telegram"`.

## 5. Safeguards on outbound messages

Messages leave the server only after all of these pass:

1. **The agent cannot send.** Its tools only *propose* an email, Telegram
   message or order cancellation.
2. **The customer must confirm**, by voice ("أيوه ابعت") or with the UI button. "No" always wins
   over "yes" in the same sentence. For a pending *cancellation*, "ألغيه" counts as yes.
3. **Server policy re-checks** the message. The recipient address must be valid,
   and must be on `EMAIL_ALLOWED_DOMAINS` if that is set. The Telegram chat must
   be allow-listed. Messages that look like they contain a card number are
   refused. Secrets are redacted, Telegram HTML is escaped, and every message
   carries a footer saying it came from a demo assistant of a fictional company.
4. **Rate limits:** `RATE_LIMIT_OUTBOUND_PER_HOUR` per conversation (×10 globally).
5. **Audit:** every attempt (sent / failed / blocked) is written to the
   `action_audit` table. Logs mask addresses and tokens.

Operator endpoints (`POST /api/v1/integrations/email/send`, `/telegram/send`)
send directly, without a conversation. They are **disabled unless `API_KEY` is set**
and require the `X-API-Key` header.
