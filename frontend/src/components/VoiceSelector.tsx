import { useRef, useState } from "react";
import { api, type Voice, type VoiceId } from "../lib/api";
import { type Lang, translate } from "../lib/i18n";
import { PlayIcon, StopIcon } from "./Icons";

interface Props {
  lang: Lang;
  voices: Voice[];
  value: VoiceId;
  onChange: (voice: VoiceId) => void;
}

export function VoiceSelector({ lang, voices, value, onChange }: Props) {
  const [previewing, setPreviewing] = useState<VoiceId | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  const preview = (voice: VoiceId) => {
    audioRef.current?.pause();
    if (previewing === voice) {
      setPreviewing(null);
      return;
    }
    const audio = new Audio(api.previewUrl(voice));
    audioRef.current = audio;
    setPreviewing(voice);
    audio.onended = audio.onerror = () => setPreviewing(null);
    audio.play().catch(() => setPreviewing(null));
  };

  return (
    <fieldset className="voices">
      <legend className="sr-only">{translate(lang, "voice")}</legend>
      {voices.map((v) => (
        <div key={v.id} className={`voice ${value === v.id ? "selected" : ""}`}>
          <label>
            <input type="radio" name="voice" value={v.id} checked={value === v.id} onChange={() => onChange(v.id)} />
            <span className="voice-icon" aria-hidden>{v.gender === "female" ? "♀" : "♂"}</span>
            <VoiceLabel text={lang === "ar" ? v.label_ar : v.label_en} />
          </label>
          <button
            className="icon-btn"
            onClick={() => preview(v.id)}
            aria-label={`${translate(lang, "preview")} ${lang === "ar" ? v.label_ar : v.label_en}`}
          >
            {previewing === v.id ? <StopIcon /> : <PlayIcon />}
          </button>
        </div>
      ))}
    </fieldset>
  );
}

/** "Salma (Egyptian female)" → name + detail; the detail is hidden on narrow screens. */
function VoiceLabel({ text }: { text: string }) {
  const cut = text.indexOf(" (");
  if (cut < 0) return <span className="voice-name">{text}</span>;
  return (
    <span className="voice-name">
      {text.slice(0, cut)}
      <span className="voice-detail"> {text.slice(cut + 1)}</span>
    </span>
  );
}
