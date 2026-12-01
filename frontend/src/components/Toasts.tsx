import type { Notice } from "../hooks/useVoiceAgent";
import { type Lang, type StringKey, translate } from "../lib/i18n";
import { AlertIcon, CheckIcon, InfoIcon } from "./Icons";

const ICON = { error: AlertIcon, success: CheckIcon, info: InfoIcon } as const;

export function Toasts({ lang, notices }: { lang: Lang; notices: Notice[] }) {
  return (
    <div className="toasts" aria-live="assertive">
      {notices.map((n) => {
        const Icon = ICON[n.kind];
        return (
          <div key={n.id} className={`toast glass toast-${n.kind}`} dir="auto">
            <span className="toast-icon" aria-hidden><Icon /></span>
            <span>
              {n.key ? translate(lang, n.key as StringKey) : null}
              {n.key && n.text ? " " : null}
              {n.text}
            </span>
          </div>
        );
      })}
    </div>
  );
}
