import type { Notice } from "../hooks/useVoiceAgent";
import { type Lang, type StringKey, translate } from "../lib/i18n";

export function Toasts({ lang, notices }: { lang: Lang; notices: Notice[] }) {
  return (
    <div className="toasts" aria-live="assertive">
      {notices.map((n) => (
        <div key={n.id} className={`toast toast-${n.kind}`} dir="auto">
          {n.key ? translate(lang, n.key as StringKey) : null}
          {n.key && n.text ? " " : null}
          {n.text}
        </div>
      ))}
    </div>
  );
}
