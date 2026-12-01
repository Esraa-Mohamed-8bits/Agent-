import type { ConversationSummary } from "../lib/api";
import { type Lang, translate } from "../lib/i18n";
import { ChatIcon, PlusIcon } from "./Icons";

interface Props {
  lang: Lang;
  conversations: ConversationSummary[];
  currentId: string | null;
  open: boolean;
  degraded: boolean;
  onSelect: (id: string) => void;
  onNew: () => void;
  onClose: () => void;
}

export function Sidebar({ lang, conversations, currentId, open, degraded, onSelect, onNew, onClose }: Props) {
  const t = (key: Parameters<typeof translate>[1]) => translate(lang, key);
  const format = new Intl.DateTimeFormat(lang === "ar" ? "ar-EG" : "en-GB", {
    dateStyle: "short",
    timeStyle: "short",
  });
  return (
    <>
      <div className={`scrim ${open ? "show" : ""}`} onClick={onClose} aria-hidden />
      <aside className={`sidebar glass ${open ? "open" : ""}`} aria-label={t("history")}>
        <div className="brand">
          <span className="brand-mark" aria-hidden />
          <div className="brand-text">
            <h1>Sira <span className="brand-ai">AI</span></h1>
            <p>{t("appSubtitle")}</p>
          </div>
        </div>

        <button className="btn btn-primary new-chat" onClick={onNew}>
          <PlusIcon /> {t("newConversation")}
        </button>

        <h2 className="sidebar-title">{t("history")}</h2>
        {conversations.length === 0 ? (
          <p className="muted small">{t("noHistory")}</p>
        ) : (
          <ul className="history">
            {conversations.map((c) => (
              <li key={c.id}>
                <button
                  className={`history-item ${c.id === currentId ? "active" : ""}`}
                  onClick={() => onSelect(c.id)}
                  aria-current={c.id === currentId ? "true" : undefined}
                >
                  <span className="history-icon" aria-hidden><ChatIcon /></span>
                  <span className="history-text">
                    <span className="history-title" dir="auto">{c.title || t("newConversation")}</span>
                    <span className="history-meta">
                      {format.format(new Date(c.updated_at))} · {c.message_count ?? 0} {t("messages")}
                    </span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}

        <p className="sidebar-foot small muted">
          {t("demoNotice")}
          {degraded && <span className="degraded"> · {t("serviceDegraded")}</span>}
        </p>
      </aside>
    </>
  );
}
