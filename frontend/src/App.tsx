import { useCallback, useEffect, useRef, useState } from "react";
import { ChatView } from "./components/ChatView";
import { ConfirmCard } from "./components/ConfirmCard";
import { Dock } from "./components/Dock";
import { GearIcon, GlobeIcon, MenuIcon } from "./components/Icons";
import { Orb } from "./components/Orb";
import { Sidebar } from "./components/Sidebar";
import { ThemeToggle } from "./components/ThemeToggle";
import { Toasts } from "./components/Toasts";
import { VoiceSelector } from "./components/VoiceSelector";
import { useVoiceAgent } from "./hooks/useVoiceAgent";
import {
  api,
  type ConversationSummary,
  getApiKey,
  type Readiness,
  setApiKey,
  type Voice,
  type VoiceId,
} from "./lib/api";
import { type Lang, SUGGESTIONS, translate } from "./lib/i18n";

function loadLang(): Lang {
  try {
    return localStorage.getItem("sira.lang") === "en" ? "en" : "ar";
  } catch {
    return "ar";
  }
}

export default function App() {
  const [lang, setLang] = useState<Lang>(loadLang);
  const [voices, setVoices] = useState<Voice[]>([]);
  const [voice, setVoice] = useState<VoiceId>("female");
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [currentId, setCurrentId] = useState<string | null>(null);
  const [readiness, setReadiness] = useState<Readiness | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [keyDraft, setKeyDraft] = useState(getApiKey);
  const t = (key: Parameters<typeof translate>[1]) => translate(lang, key);

  const agent = useVoiceAgent(currentId, voice);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
    try {
      localStorage.setItem("sira.lang", lang);
    } catch {
      /* ignore */
    }
  }, [lang]);

  const refreshConversations = useCallback(async () => {
    try {
      const list = await api.conversations();
      setConversations(list);
      return list;
    } catch {
      return [];
    }
  }, []);

  const newConversation = useCallback(async () => {
    const created = await api.createConversation(voice);
    setCurrentId(created.id);
    setSidebarOpen(false);
    await refreshConversations();
  }, [voice, refreshConversations]);

  const bootstrap = useCallback(async () => {
    api.voices().then(setVoices).catch(() => undefined);
    api.readiness().then(setReadiness).catch(() => undefined);
    const list = await refreshConversations();
    const latest = list[0];
    if (latest && !latest.message_count) {
      setCurrentId(latest.id);
      setVoice(latest.voice);
    } else {
      const created = await api.createConversation("female").catch(() => null);
      if (created) {
        setCurrentId(created.id);
        await refreshConversations();
      }
    }
  }, [refreshConversations]);

  // StrictMode runs effects twice in development; bootstrap only once.
  const bootstrapped = useRef(false);
  useEffect(() => {
    if (bootstrapped.current) return;
    bootstrapped.current = true;
    void bootstrap();
  }, [bootstrap]);

  // Refresh the history list whenever a turn finishes (status leaves "processing").
  const turnInFlight = agent.status === "processing";
  useEffect(() => {
    if (!turnInFlight && agent.messages.length) void refreshConversations();
  }, [turnInFlight, agent.messages.length, refreshConversations]);

  const selectConversation = (id: string) => {
    const conversation = conversations.find((c) => c.id === id);
    if (conversation) setVoice(conversation.voice);
    setCurrentId(id);
    setSidebarOpen(false);
  };

  const degraded = readiness?.status === "degraded";
  const empty = agent.messages.length === 0;
  const last = agent.messages[agent.messages.length - 1];
  const thinking = agent.status === "processing" && (!last || last.role === "user");
  const offline = agent.status === "connecting" || agent.status === "offline";

  const orb = (size: "hero" | "dock") => (
    <Orb
      size={size}
      status={agent.status}
      micOn={agent.micOn}
      disabled={offline}
      label={agent.micOn ? t("stopListening") : t("startTalking")}
      getLevel={agent.getLevel}
      onClick={() => void (agent.micOn ? agent.stopMic() : agent.startMic())}
    />
  );

  return (
    <div className="app">
      <div className="backdrop" aria-hidden>
        <span className="blob blob-1" />
        <span className="blob blob-2" />
        <span className="blob blob-3" />
      </div>

      <Sidebar
        lang={lang}
        conversations={conversations}
        currentId={currentId}
        open={sidebarOpen}
        degraded={degraded}
        onSelect={selectConversation}
        onNew={() => void newConversation()}
        onClose={() => setSidebarOpen(false)}
      />

      <main className="main">
        <header className="topbar">
          <button className="icon-btn menu-btn" onClick={() => setSidebarOpen(true)} aria-label={t("history")}>
            <MenuIcon />
          </button>
          <div className="topbar-brand">
            <span className="brand-mark small" aria-hidden />
            <strong>Sira</strong>
          </div>
          <VoiceSelector lang={lang} voices={voices} value={voice} onChange={setVoice} />
          <div className="topbar-actions">
            <button className="pill-btn" onClick={() => setLang(lang === "ar" ? "en" : "ar")}>
              <GlobeIcon /> <span>{t("languageToggle")}</span>
            </button>
            <ThemeToggle lang={lang} />
            <button
              className="icon-btn"
              onClick={() => setSettingsOpen((v) => !v)}
              aria-label={t("settings")}
              aria-expanded={settingsOpen}
            >
              <GearIcon />
            </button>
          </div>
        </header>

        {settingsOpen && (
          <form
            className="settings glass"
            onSubmit={(e) => {
              e.preventDefault();
              setApiKey(keyDraft.trim());
              setSettingsOpen(false);
              void bootstrap();
            }}
          >
            <label>
              {t("apiKey")}
              <input type="password" value={keyDraft} onChange={(e) => setKeyDraft(e.target.value)} autoComplete="off" dir="ltr" />
            </label>
            <button className="btn btn-primary" type="submit">{t("save")}</button>
          </form>
        )}

        {empty ? (
          <section className="hero">
            {orb("hero")}
            <h2 className="hero-title">{t("emptyTitle")}</h2>
            <p className="hero-body muted">{t("emptyBody")}</p>
            <div className="suggestions" aria-label={t("tryAsking")}>
              {SUGGESTIONS[lang].map((s) => (
                <button key={s} className="suggestion" dir="auto" disabled={offline} onClick={() => void agent.sendText(s)}>
                  {s}
                </button>
              ))}
            </div>
          </section>
        ) : (
          <ChatView lang={lang} messages={agent.messages} thinking={thinking} onReplay={agent.replay} />
        )}

        {agent.pendingAction && (
          <ConfirmCard lang={lang} action={agent.pendingAction} onDecide={(d) => void agent.confirm(d)} />
        )}

        <Dock
          lang={lang}
          status={agent.status}
          lastLatencyMs={agent.lastLatencyMs}
          orb={empty ? null : orb("dock")}
          onSend={(text) => void agent.sendText(text)}
          onStop={agent.stopPlayback}
        />
      </main>

      <Toasts lang={lang} notices={agent.notices} />
    </div>
  );
}
