import { useCallback, useEffect, useRef, useState } from "react";
import { ChatView } from "./components/ChatView";
import { ConfirmCard } from "./components/ConfirmCard";
import { Controls } from "./components/Controls";
import { GearIcon, MenuIcon } from "./components/Icons";
import { Sidebar } from "./components/Sidebar";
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
import { type Lang, translate } from "./lib/i18n";

function loadLang(): Lang {
  try {
    return localStorage.getItem("neurova.lang") === "en" ? "en" : "ar";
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
      localStorage.setItem("neurova.lang", lang);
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

  return (
    <div className="app">
      <header className="topbar">
        <button className="icon-btn menu-btn" onClick={() => setSidebarOpen(true)} aria-label={t("history")}>
          <MenuIcon />
        </button>
        <div className="brand">
          <img src="/favicon.svg" alt="" width={36} height={36} />
          <div>
            <h1>Neurova AI <span className="brand-ar">· نيورا</span></h1>
            <p className="brand-sub">{t("appSubtitle")}</p>
          </div>
        </div>
        <div className="topbar-actions">
          <button className="btn btn-ghost" onClick={() => setLang(lang === "ar" ? "en" : "ar")}>
            {t("languageToggle")}
          </button>
          <button className="icon-btn" onClick={() => setSettingsOpen((v) => !v)} aria-label={t("settings")} aria-expanded={settingsOpen}>
            <GearIcon />
          </button>
        </div>
      </header>

      {settingsOpen && (
        <form
          className="settings"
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

      <div className="layout">
        <Sidebar
          lang={lang}
          conversations={conversations}
          currentId={currentId}
          open={sidebarOpen}
          onSelect={selectConversation}
          onNew={() => void newConversation()}
          onClose={() => setSidebarOpen(false)}
        />

        <main className="main">
          <div className="main-head">
            <VoiceSelector lang={lang} voices={voices} value={voice} onChange={setVoice} />
            <p className="demo-notice small muted">
              {t("demoNotice")}
              {degraded && <span className="degraded"> · {t("serviceDegraded")}</span>}
            </p>
          </div>

          <ChatView lang={lang} messages={agent.messages} onReplay={agent.replay} />

          {agent.pendingAction && (
            <ConfirmCard lang={lang} action={agent.pendingAction} onDecide={(d) => void agent.confirm(d)} />
          )}

          <Controls
            lang={lang}
            status={agent.status}
            micOn={agent.micOn}
            lastLatencyMs={agent.lastLatencyMs}
            onToggleMic={() => void (agent.micOn ? agent.stopMic() : agent.startMic())}
            onSend={(text) => void agent.sendText(text)}
            onStop={agent.stopPlayback}
          />
        </main>
      </div>

      <Toasts lang={lang} notices={agent.notices} />
    </div>
  );
}
