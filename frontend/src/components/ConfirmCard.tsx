import type { PendingAction } from "../lib/api";
import { type Lang, translate } from "../lib/i18n";

interface Props {
  lang: Lang;
  action: PendingAction;
  onDecide: (decision: "yes" | "no") => void;
}

function describe(action: PendingAction): string[] {
  const p = action.payload as Record<string, string>;
  if (action.kind === "email") return [`→ ${p.to}`, p.subject, p.body].filter(Boolean);
  if (action.kind === "telegram") return [p.message].filter(Boolean);
  return [p.order_id].filter(Boolean);
}

export function ConfirmCard({ lang, action, onDecide }: Props) {
  const t = (key: Parameters<typeof translate>[1]) => translate(lang, key);
  const [first, ...rest] = describe(action);
  return (
    <section className="confirm" role="alertdialog" aria-labelledby="confirm-title">
      <div className="confirm-head">
        <span className="confirm-badge">!</span>
        <div>
          <h3 id="confirm-title">{t("confirmTitle")}</h3>
          <p className="muted small">{t(`kind_${action.kind}`)}</p>
        </div>
      </div>
      <div className="confirm-body" dir="auto">
        {first && <strong>{first}</strong>}
        {rest.map((line, i) => (
          <p key={i} className={i === rest.length - 1 && rest.length > 1 ? "confirm-text" : ""}>{line}</p>
        ))}
      </div>
      <div className="confirm-actions">
        <button className="btn btn-primary" onClick={() => onDecide("yes")}>{t("confirmYes")}</button>
        <button className="btn" onClick={() => onDecide("no")}>{t("confirmNo")}</button>
      </div>
    </section>
  );
}
