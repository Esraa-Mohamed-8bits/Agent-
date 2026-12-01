import { type FormEvent, useState } from "react";
import type { AgentStatus } from "../hooks/useVoiceAgent";
import { type Lang, translate } from "../lib/i18n";
import { SendIcon, StopIcon } from "./Icons";

interface Props {
  lang: Lang;
  status: AgentStatus;
  lastLatencyMs: number | null;
  orb: React.ReactNode | null;
  onSend: (text: string) => void;
  onStop: () => void;
}

const STATUS_KEY: Record<AgentStatus, Parameters<typeof translate>[1]> = {
  connecting: "connecting",
  offline: "offline",
  idle: "idle",
  listening: "listening",
  userSpeaking: "userSpeaking",
  processing: "processing",
  speaking: "speaking",
};

/** Bottom dock: the orb (once a conversation has started), live status, and the text composer. */
export function Dock({ lang, status, lastLatencyMs, orb, onSend, onStop }: Props) {
  const t = (key: Parameters<typeof translate>[1]) => translate(lang, key);
  const [text, setText] = useState("");
  const disabled = status === "connecting" || status === "offline";

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const value = text.trim();
    if (!value) return;
    onSend(value);
    setText("");
  };

  return (
    <div className={`dock glass ${orb ? "with-orb" : ""}`}>
      <div className="dock-row">
        <div className={`status-pill status-${status}`} role="status" aria-live="polite">
          <span className="status-dot" aria-hidden />
          {t(STATUS_KEY[status])}
        </div>
        {orb && <div className="dock-orb">{orb}</div>}
        <div className="dock-row-end">
          {status === "speaking" && (
            <button className="chip" onClick={onStop}>
              <StopIcon /> {t("stop")}
            </button>
          )}
          {lastLatencyMs !== null && (
            <span className="latency" title={t("latencyHint")}>
              {t("latency")}{" "}
              <strong className={lastLatencyMs < 3000 ? "good" : "slow"}>{(lastLatencyMs / 1000).toFixed(2)}s</strong>
            </span>
          )}
        </div>
      </div>
      <form className="composer" onSubmit={submit}>
        <input
          dir="auto"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={t("typePlaceholder")}
          aria-label={t("typePlaceholder")}
          disabled={disabled}
          maxLength={2000}
        />
        <button className="send-btn" type="submit" disabled={disabled || !text.trim()} aria-label={t("send")}>
          <SendIcon />
        </button>
      </form>
    </div>
  );
}
