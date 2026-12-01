import { useEffect, useRef } from "react";
import type { ChatMessage } from "../hooks/useVoiceAgent";
import { type Lang, translate } from "../lib/i18n";
import { PlayIcon } from "./Icons";

interface Props {
  lang: Lang;
  messages: ChatMessage[];
  thinking: boolean;
  onReplay: (audio: Uint8Array) => void;
}

export function ChatView({ lang, messages, thinking, onReplay }: Props) {
  const t = (key: Parameters<typeof translate>[1]) => translate(lang, key);
  const endRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // Block body on purpose: newer browsers return a Promise from scrollIntoView,
    // and an effect must never return anything but a cleanup function.
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, thinking]);

  return (
    <div className="chat" role="log" aria-live="polite">
      {messages.map((m) => (
        <div key={m.id} className={`msg msg-${m.role}`}>
          {m.role === "assistant" && <span className="avatar" aria-hidden />}
          <div className={`bubble ${m.role} ${m.streaming ? "streaming" : ""}`}>
            <span className="sr-only">{m.role === "user" ? t("you") : t("agent")}: </span>
            {/* dir="auto" lets English or mixed replies render left-to-right */}
            <p dir="auto">{m.text}</p>
            {m.role === "assistant" && (m.audio || m.latencyMs !== undefined) && (
              <div className="bubble-tools">
                {m.audio && (
                  <button className="chip" onClick={() => onReplay(m.audio!)}>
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
      {thinking && (
        <div className="msg msg-assistant">
          <span className="avatar" aria-hidden />
          <div className="bubble assistant typing" aria-label={t("typing")}>
            <i /><i /><i />
          </div>
        </div>
      )}
      <div ref={endRef} />
    </div>
  );
}
