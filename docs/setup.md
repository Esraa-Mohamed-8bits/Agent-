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
You need: a Gmail account you can sign in to, and about 15 minutes. Google renames
console menus from time to time; older names are given in brackets.

**A. Create a project**
1. Open <https://console.cloud.google.com/> and sign in with your Gmail account.
2. Click the project picker at the top of the page → **New project** → name it
   `sira-email` → **Create**. Make sure the new project is selected at the top.

**B. Turn on the Gmail API**
3. Search for **Gmail API** in the top search bar → open it → **Enable**.

**C. Configure the sign-in screen** (*Google Auth Platform*; formerly *OAuth consent screen*)
4. Menu → **APIs & Services → OAuth consent screen** (or **Google Auth Platform**) →
   **Get started**.
5. App name `Sira`, user support email = your Gmail → Next → Audience: **External**
   → Next → contact email = your Gmail → agree → **Create**.
6. Open **Audience** → under **Test users** click **Add users** → add **your own Gmail
   address** → Save. *(Skipping this step causes "Access blocked: … has not completed
   the Google verification process".)* Leave the publishing status as **Testing**.

**D. Create the client ID and secret**
7. Open **Clients** (*Credentials → Create credentials → OAuth client ID*) →
   **Create client** → Application type **Desktop app** → name `sira` → **Create**.
   *(Choose **Desktop app**, not "Web application", or sign-in fails with
   `redirect_uri_mismatch`.)*
8. Copy the **Client ID** (ends in `.apps.googleusercontent.com`) and the
   **Client secret** (starts with `GOCSPX-`).

**E. Get the refresh token** (works in a Codespaces terminal or on your computer)
9. Run, with your two values:
   ```bash
   python scripts/gmail_oauth.py YOUR_CLIENT_ID YOUR_CLIENT_SECRET
   ```
10. Open the printed link and sign in with the **same Gmail you added as a test user**.
11. Google says *"Google hasn't verified this app"*: click **Continue** (or
    **Advanced → Go to Sira (unsafe)**). This is normal for your own test app.
    Tick **Send email on your behalf** → **Continue**.
12. *On your own computer* the script finishes by itself. *In Codespaces* the browser
    then shows **"This site can't be reached"**, which is expected: copy the **whole
    address** from the address bar (`http://127.0.0.1:8765/?state=…&code=…`), paste
    it into the terminal and press Enter. Do this within a few minutes; the code
    expires.
13. The script prints `GMAIL_REFRESH_TOKEN=1//0…`. Keep it secret.

**F. Put the values in `.env`** (repository root; no quotes, no spaces around `=`)
```
EMAIL_PROVIDER=gmail_api
GMAIL_CLIENT_ID=1234567890-abc….apps.googleusercontent.com
GMAIL_CLIENT_SECRET=GOCSPX-…
GMAIL_REFRESH_TOKEN=1//0…
GMAIL_SENDER=the.same.address@gmail.com
```
`GMAIL_SENDER` must be the Gmail account you signed in with in step 10.

**G. Restart and check**
14. Docker: `docker compose up -d` (not `restart`). Without Docker: stop and start uvicorn.
15. Open `/api/v1/integrations/status`: `"email": true` and an empty `missing.email`.
16. Real test: `cd backend && LIVE_EMAIL_TO=you@example.com pytest -m live -k email`.

| Error | Fix |
|---|---|
| Access blocked: has not completed the Google verification process | Step 6: add your Gmail as a test user. |
| `redirect_uri_mismatch` | Step 7: the client must be a **Desktop app**. |
| `invalid_client` | The client ID or secret was copied wrongly (extra space or a missing character). |
| `invalid_grant` while running the script | The pasted address was old or used already: run the script again. |
| "No refresh token returned" | Remove "Sira" at <https://myaccount.google.com/permissions>, run the script again. |
| Sending stops working after about a week | Refresh tokens expire after 7 days while the app is in *Testing*: repeat steps 9–13. |

The scope is `gmail.send` only: the app can send, but cannot read your mailbox.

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
