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

/** Segmented voice switch with a preview button per voice. */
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
      {voices.map((v) => {
        const label = lang === "ar" ? v.label_ar : v.label_en;
        const cut = label.indexOf(" (");
        const name = cut < 0 ? label : label.slice(0, cut);
        return (
          <div key={v.id} className={`voice ${value === v.id ? "selected" : ""}`}>
            <label title={label}>
              <input type="radio" name="voice" value={v.id} checked={value === v.id} onChange={() => onChange(v.id)} />
              <span className={`voice-avatar voice-${v.gender}`} aria-hidden>{v.gender === "female" ? "♀" : "♂"}</span>
              <span className="voice-name">{name}</span>
            </label>
            <button
              className={`voice-play ${previewing === v.id ? "playing" : ""}`}
              onClick={() => preview(v.id)}
              aria-label={`${translate(lang, "preview")} ${label}`}
              title={translate(lang, "preview")}
            >
              {previewing === v.id ? <StopIcon /> : <PlayIcon />}
            </button>
          </div>
        );
      })}
    </fieldset>
  );
}
