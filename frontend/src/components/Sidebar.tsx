import type { ConversationSummary } from "../lib/api";
import { type Lang, translate } from "../lib/i18n";
import { PlusIcon } from "./Icons";

interface Props {
  lang: Lang;
  conversations: ConversationSummary[];
  currentId: string | null;
  open: boolean;
  onSelect: (id: string) => void;
  onNew: () => void;
  onClose: () => void;
}

export function Sidebar({ lang, conversations, currentId, open, onSelect, onNew, onClose }: Props) {
  const t = (key: Parameters<typeof translate>[1]) => translate(lang, key);
  const format = new Intl.DateTimeFormat(lang === "ar" ? "ar-EG" : "en-GB", {
    dateStyle: "short",
    timeStyle: "short",
  });
  return (
    <>
      <div className={`scrim ${open ? "show" : ""}`} onClick={onClose} aria-hidden />
      <aside className={`sidebar ${open ? "open" : ""}`} aria-label={t("history")}>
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
                  <span className="history-title" dir="auto">{c.title || t("newConversation")}</span>
                  <span className="history-meta">
                    {format.format(new Date(c.updated_at))} · {c.message_count ?? 0} {t("messages")}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </aside>
    </>
  );
}
