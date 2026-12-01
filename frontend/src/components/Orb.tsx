import { useEffect, useRef } from "react";
import type { AgentStatus } from "../hooks/useVoiceAgent";
import { MicIcon } from "./Icons";

interface Props {
  status: AgentStatus;
  micOn: boolean;
  size: "hero" | "dock";
  label: string;
  disabled: boolean;
  getLevel: () => number;
  onClick: () => void;
}

/**
 * The voice orb doubles as the microphone button. Its colours follow the agent's
 * state, and its size follows the live loudness (the caller's mic while they
 * speak, the agent's voice while it answers), smoothed per animation frame.
 */
export function Orb({ status, micOn, size, label, disabled, getLevel, onClick }: Props) {
  const ref = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    const reduceMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (reduceMotion) return;
    let frame = 0;
    let smoothed = 0;
    const tick = () => {
      const target = getLevel();
      // Fast attack, slow release: reacts to syllables without flickering.
      smoothed += (target - smoothed) * (target > smoothed ? 0.5 : 0.12);
      ref.current?.style.setProperty("--level", smoothed.toFixed(3));
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [getLevel]);

  return (
    <button
      ref={ref}
      type="button"
      className={`orb orb-${size}`}
      data-status={status}
      data-mic={micOn ? "on" : "off"}
      onClick={onClick}
      disabled={disabled}
      aria-pressed={micOn}
      aria-label={label}
    >
      <span className="orb-glow" aria-hidden />
      <span className="orb-ring" aria-hidden />
      <span className="orb-ring orb-ring-2" aria-hidden />
      <span className="orb-body" aria-hidden>
        <span className="orb-swirl" />
        <span className="orb-shine" />
      </span>
      <span className="orb-icon" aria-hidden>
        {micOn ? <span className="orb-bars"><i /><i /><i /><i /></span> : <MicIcon />}
      </span>
    </button>
  );
}
