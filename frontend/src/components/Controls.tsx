import { type FormEvent, useState } from "react";
import type { AgentStatus } from "../hooks/useVoiceAgent";
import { type Lang, translate } from "../lib/i18n";
import { MicIcon, MicOffIcon, SendIcon, StopIcon } from "./Icons";

interface Props {
  lang: Lang;
  status: AgentStatus;
  micOn: boolean;
  lastLatencyMs: number | null;
  onToggleMic: () => void;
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

export function Controls({ lang, status, micOn, lastLatencyMs, onToggleMic, onSend, onStop }: Props) {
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
    <div className="controls">
      <div className="controls-row">
        <div className={`status status-${status}`} role="status" aria-live="polite">
          <span className="status-dot" aria-hidden />
          {t(STATUS_KEY[status])}
        </div>
        {lastLatencyMs !== null && (
          <div className="latency" title={t("latencyHint")}>
            {t("latency")}: <strong className={lastLatencyMs < 3000 ? "good" : "slow"}>{(lastLatencyMs / 1000).toFixed(2)}s</strong>
          </div>
        )}
      </div>

      <div className="mic-wrap">
        {status === "speaking" && (
          <button className="icon-btn stop-btn" onClick={onStop} aria-label="stop">
            <StopIcon />
          </button>
        )}
        <button
          className={`mic ${micOn ? "on" : ""} mic-${status}`}
          onClick={onToggleMic}
          disabled={disabled}
          aria-pressed={micOn}
          aria-label={micOn ? t("stopListening") : t("startTalking")}
        >
          <span className="mic-ring" aria-hidden />
          {micOn ? <MicIcon /> : <MicOffIcon />}
        </button>
        <span className="mic-caption">{micOn ? t("stopListening") : t("startTalking")}</span>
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
        <button className="icon-btn send" type="submit" disabled={disabled || !text.trim()} aria-label={t("send")}>
          <SendIcon />
        </button>
      </form>
    </div>
  );
}
