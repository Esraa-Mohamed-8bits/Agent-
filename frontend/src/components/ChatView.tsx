import { useEffect, useRef } from "react";
import type { ChatMessage } from "../hooks/useVoiceAgent";
import { type Lang, translate } from "../lib/i18n";
import { PlayIcon } from "./Icons";

interface Props {
  lang: Lang;
  messages: ChatMessage[];
  onReplay: (audio: Uint8Array) => void;
}

export function ChatView({ lang, messages, onReplay }: Props) {
  const t = (key: Parameters<typeof translate>[1]) => translate(lang, key);
  const endRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // Block body on purpose: newer browsers return a Promise from scrollIntoView,
    // and an effect must never return anything but a cleanup function.
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages]);

  if (messages.length === 0) {
    return (
      <div className="empty">
        <div className="empty-orb" aria-hidden />
        <h2>{t("emptyTitle")}</h2>
        <p className="muted">{t("emptyBody")}</p>
      </div>
    );
  }
  return (
    <div className="chat" role="log" aria-live="polite">
      {messages.map((m) => (
        <div key={m.id} className={`bubble-row ${m.role}`}>
          <div className={`bubble ${m.role} ${m.streaming ? "streaming" : ""}`}>
            <div className="bubble-author">{m.role === "user" ? t("you") : t("agent")}</div>
            {/* dir="auto" lets English or mixed replies render left-to-right */}
            <p dir="auto">{m.text}</p>
            {m.role === "assistant" && (m.audio || m.latencyMs !== undefined) && (
              <div className="bubble-tools">
                {m.audio && (
                  <button className="chip" onClick={() => onReplay(m.audio!)} aria-label={t("replay")}>
                    <PlayIcon /> {t("replay")}
                  </button>
                )}
                {m.latencyMs !== undefined && (
                  <span className="chip chip-quiet" title={t("latencyHint")}>
                    ⏱ {(m.latencyMs / 1000).toFixed(2)}s
                  </span>
                )}
              </div>
            )}
          </div>
        </div>
      ))}
      <div ref={endRef} />
    </div>
  );
}
