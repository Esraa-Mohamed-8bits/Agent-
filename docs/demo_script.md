# Neurova AI: Demonstration Video Script

**Target length:** about 5 minutes (allowed: 2–7). **Presenter:** at least one team
member, on camera or as a voice-over (course requirement). **Language:** narration
in English; the conversation with the agent is in Egyptian Arabic.

The customer lines below use the fictional store's demo data
(`backend/app/data/knowledge_base.json`). The agent's replies are **not
scripted**: they are generated live, so they will differ in wording from take to
take. Record what actually happens. Do not edit replies or splice in audio from
another take.

## Before recording (checklist)

| # | Check | How |
|---|---|---|
| 1 | App runs | `docker compose up --build -d`, or `cd backend && uvicorn app.main:app --host 0.0.0.0 --port 8000` |
| 2 | Services configured | `http://localhost:8000/health/ready`: `llm`, `stt`, `tts` must be `true`; `email` and `telegram` too for scenes 6–7 |
| 3 | Email works | Gmail credentials in `.env` (docs/setup.md §3), then `cd backend && LIVE_EMAIL_TO=<your test address> pytest -m live -k email`. **Scene 6 must not be recorded until a real email has arrived.** |
| 4 | Telegram works | Bot token and your chat id in `TELEGRAM_ALLOWED_CHAT_IDS` (docs/setup.md §4), then `cd backend && pytest -m live -k telegram`. Same rule for scene 7. |
| 5 | Model budget | Record early in the day. The free default model has a daily budget, and the fallback model sounds more formal. Don't run evaluations on the same key the same day. |
| 6 | Audio | Headset or quiet room; Chrome or Edge; allow the microphone. Close other tabs that use audio. |
| 7 | Screens ready | Tabs open: the app (`/`), Swagger UI (`/docs`), the Gmail inbox of the test address, and Telegram (desktop or phone mirrored). |

If email or Telegram are not configured on the day, **drop scenes 6–7** rather
than faking them, and say in the narration that they were covered by tests only.
The video stays within 2–7 minutes without them.

## Recording sequence and narration

### Scene 1: Introduction (0:00–0:30)
**Screen:** the app's start page (Arabic layout), then the architecture diagram (report Figure 1).

> "This is Neurova AI, a real-time voice agent for customer service in Egyptian
> Arabic and Modern Standard Arabic. It works for Neurova Electronics, a fictional
> online store we created for the project. You speak in the browser; it listens,
> answers from the store's policies in a native Egyptian voice, remembers the
> conversation, and can send emails and Telegram messages, always after asking
> you first. Everything runs on free services: Whisper for speech recognition, an
> open model on Groq, and Microsoft's Egyptian voices."

### Scene 2: Start a voice conversation in Egyptian Arabic (0:30–1:00)
**Screen:** click **new conversation**, choose the **female** voice (play the preview), tap the mic.

**Customer says:** «أهلًا، أنا اسمي منى.»

> "I start a conversation and pick the female voice, Salma. I just talk: the
> browser detects when I stop, and the reply starts streaming back. Our
> measured median is about two and a half seconds."

Point out: the transcript bubble, the streamed reply text, and the status line
(listening → thinking → speaking).

### Scene 3: A customer-service question (1:00–1:40)
**Customer says:** «الشحن لإسكندرية بياخد قد إيه وبكام؟»

*(Expected from the knowledge base: 3–5 working days, 75 EGP, free from 3000 EGP.)*

**Customer says:** «طب الأوردر NV-10234 وصل فين؟»

> "It answers from the store's policy. For the order, it calls a lookup tool
> and reads the order number back digit by digit."

### Scene 4: Conversational context (1:40–2:10)
**Customer says:** «فاكرة اسمي إيه؟» then «وهو هيوصل إمتى؟»

> "It remembers my name, and 'it' in the second question refers to the order
> from before. I didn't repeat the number."

*(Optional barge-in:* start talking while the agent speaks; the audio stops at once.*)*

### Scene 5: Switch between male and female voices (2:10–2:40)
**Screen:** voice selector → **male** (Shakir) → play the preview.

**Customer says:** «سياسة الاسترجاع إيه؟»

> "I switch to the male voice. The change applies from the next reply, and
> the rest of the conversation keeps that voice."

### Scene 6: Send an email through the agent (2:40–3:25), *only if a live email was verified*
**Customer says:** «ممكن تبعتيلي ملخص المكالمة على الإيميل؟» … give the test address when asked.

> "Sending an email has consequences outside the conversation, so the agent
> only *proposes* it. It reads back the address and asks me to confirm. Nothing
> is sent until I say yes."

**Customer says:** «أيوه ابعتي.» → switch to the Gmail tab and show the received summary.

### Scene 7: Send a Telegram notification (3:25–4:00), *only if a live message was verified*
**Customer says:** «ابعتيلي تحديث الطلب على تليجرام.» → confirm with «أيوه».

> "Telegram works the same way: a proposal, my confirmation, and a send only to
> chats on the allow-list."

Show the message arriving in Telegram.

### Scene 8: Human escalation (4:00–4:30)
**Customer says:** «الفلوس اتخصمت مني مرتين ومحدش بيرد عليا، أنا عايزة حل.»

> "A double charge is outside what the agent may resolve, so it apologises and
> hands the case to a human. A ticket is created with a summary, and staff are
> alerted."

Show the escalation toast in the UI, then `GET /api/v1/escalations` in Swagger.

*(Alternative for error handling:* ask about a product the store does not list,
«عندكم آيفون 17 برو بكام؟». The agent says it has no information and offers a
human. It does not invent a price.*)*

### Scene 9: The FastAPI service running (4:30–5:00)
**Screen:** the terminal running Uvicorn (or `docker compose ps` showing *healthy*),
then Swagger UI at `/docs`: `/health/ready`, `/metrics` (per-stage latency).

> "Behind the interface is one FastAPI service with a REST API, a WebSocket for
> real-time voice, and per-stage latency metrics. It ships as a Docker image
> and is tested on every push. Thank you for watching."

## Recording tips

* Record each scene as a separate take and join them; keep the agent's replies uncut.
* Show the screen at 1080p; zoom the browser to 125% so the Arabic text is readable.
* If a reply is wrong or slow, keep it or re-record the whole scene. Don't edit the reply.
* If the voice sounds Saudi for a moment, that is the documented backup voice
  taking over during a slow period of the free voice service (report §11).
