import { useEffect, useState } from "react";
import { type Lang, translate } from "../lib/i18n";
import { MonitorIcon, MoonIcon, SunIcon } from "./Icons";

export type Theme = "system" | "light" | "dark";
const ORDER: Theme[] = ["system", "light", "dark"];

function load(): Theme {
  try {
    const saved = localStorage.getItem("sira.theme");
    return saved === "light" || saved === "dark" ? saved : "system";
  } catch {
    return "system";
  }
}

/** Cycles system → light → dark; the choice is stored per browser. */
export function ThemeToggle({ lang }: { lang: Lang }) {
  const [theme, setTheme] = useState<Theme>(load);

  useEffect(() => {
    const root = document.documentElement;
    if (theme === "system") delete root.dataset.theme;
    else root.dataset.theme = theme;
    try {
      localStorage.setItem("sira.theme", theme);
    } catch {
      /* storage unavailable: the choice lasts for this page only */
    }
  }, [theme]);

  const next = ORDER[(ORDER.indexOf(theme) + 1) % ORDER.length];
  const label = `${translate(lang, "theme")}: ${translate(lang, `theme_${theme}`)}`;
  return (
    <button className="icon-btn" onClick={() => setTheme(next)} aria-label={label} title={label}>
      {theme === "light" ? <SunIcon /> : theme === "dark" ? <MoonIcon /> : <MonitorIcon />}
    </button>
  );
}
