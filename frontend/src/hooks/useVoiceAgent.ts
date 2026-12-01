import { MicVAD } from "@ricky0123/vad-web";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, type PendingAction, type VoiceId } from "../lib/api";
import { StreamingAudioPlayer } from "../lib/audioPlayer";
import { floatToPcm16 } from "../lib/pcm";
import { type ServerEvent, VoiceSession } from "../lib/voiceSession";

/** Silence the VAD waits for before deciding the user has finished (latency cost!). */
export const VAD_REDEMPTION_MS = 500;
const VAD_THRESHOLD = 0.5;
const VAD_THRESHOLD_WHILE_SPEAKING = 0.8; // fewer false barge-ins from echo

export type AgentStatus =
  | "connecting"
  | "offline"
  | "idle"
  | "listening"
  | "userSpeaking"
  | "processing"
  | "speaking";

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  streaming?: boolean;
  audio?: Uint8Array;
  latencyMs?: number;
  voiceFallback?: boolean;
}

export interface Notice {
  id: number;
  kind: "error" | "info" | "success";
  key?: string;
  text?: string;
}

let messageSeq = 0;
const newId = () => `m${Date.now()}_${messageSeq++}`;

export function useVoiceAgent(conversationId: string | null, voice: VoiceId) {
  const [status, setStatus] = useState<AgentStatus>("connecting");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [pendingAction, setPendingAction] = useState<PendingAction | null>(null);
  const [micOn, setMicOn] = useState(false);
  const [lastLatencyMs, setLastLatencyMs] = useState<number | null>(null);
  const [notices, setNotices] = useState<Notice[]>([]);

  const sessionRef = useRef<VoiceSession | null>(null);
  const playerRef = useRef<StreamingAudioPlayer | null>(null);
  const vadRef = useRef<MicVAD | null>(null);
  const busyRef = useRef(false); // a turn is in flight on the server
  const speechEndAtRef = useRef<number | null>(null);
  const assistantIdRef = useRef<string | null>(null);
  const micOnRef = useRef(false);
  const micLevelRef = useRef(0);

  const notify = useCallback((notice: Omit<Notice, "id">) => {
    const id = Date.now() + Math.random();
    setNotices((all) => [...all.slice(-3), { ...notice, id }]);
    window.setTimeout(() => setNotices((all) => all.filter((n) => n.id !== id)), 6000);
  }, []);

  const restingStatus = useCallback(
    (): AgentStatus => (micOnRef.current ? "listening" : "idle"),
    [],
  );

  // ─── Audio player ────────────────────────────────────────────────────
  if (!playerRef.current) playerRef.current = new StreamingAudioPlayer();
  useEffect(() => {
    const player = playerRef.current!;
    player.onPlayingChange = (playing) => {
      vadRef.current?.setOptions({
        positiveSpeechThreshold: playing ? VAD_THRESHOLD_WHILE_SPEAKING : VAD_THRESHOLD,
        negativeSpeechThreshold: (playing ? VAD_THRESHOLD_WHILE_SPEAKING : VAD_THRESHOLD) - 0.15,
      });
      if (playing) setStatus("speaking");
      else if (!busyRef.current) setStatus(restingStatus());
    };
    player.onFirstSound = (wallClockMs) => {
      const endedAt = speechEndAtRef.current;
      speechEndAtRef.current = null;
      if (endedAt === null) return;
      const afterVad = Math.round(wallClockMs - endedAt);
      const fromSpeechEnd = afterVad + VAD_REDEMPTION_MS;
      setLastLatencyMs(fromSpeechEnd);
      const id = assistantIdRef.current;
      if (id) setMessages((all) => all.map((m) => (m.id === id ? { ...m, latencyMs: fromSpeechEnd } : m)));
      sessionRef.current?.reportMetrics({
        e2e_after_vad_ms: afterVad,
        e2e_from_speech_end_ms: fromSpeechEnd,
        vad_redemption_ms: VAD_REDEMPTION_MS,
      });
    };
  }, [restingStatus]);

  // ─── Server events ───────────────────────────────────────────────────
  const handleEvent = useCallback(
    (event: ServerEvent) => {
      const player = playerRef.current!;
      switch (event.type) {
        case "state":
          if (event.state === "processing") {
            busyRef.current = true;
            setStatus("processing");
            player.beginReply();
            assistantIdRef.current = null;
          } else {
            busyRef.current = false;
            if (!player.playing) setStatus(restingStatus());
          }
          break;
        case "transcript":
          setMessages((all) => [...all, { id: newId(), role: "user", text: event.text }]);
          break;
        case "no_speech":
          speechEndAtRef.current = null;
          notify({ kind: "info", key: "noSpeech" });
          break;
        case "text_delta": {
          const id = assistantIdRef.current;
          if (id) {
            setMessages((all) => all.map((m) => (m.id === id ? { ...m, text: m.text + event.text } : m)));
          } else {
            const created = newId();
            assistantIdRef.current = created;
            setMessages((all) => [...all, { id: created, role: "assistant", text: event.text, streaming: true }]);
          }
          break;
        }
        case "final": {
          const id = assistantIdRef.current;
          if (id) {
            setMessages((all) => all.map((m) => (m.id === id ? { ...m, text: event.text, streaming: false } : m)));
          } else {
            const created = newId();
            assistantIdRef.current = created;
            setMessages((all) => [...all, { id: created, role: "assistant", text: event.text }]);
          }
          break;
        }
        case "pending_action":
          setPendingAction(event.action);
          break;
        case "action_result":
          setPendingAction(null);
          if (event.status === "sent" || event.status === "done") notify({ kind: "success", text: "✓" });
          break;
        case "escalated":
          notify({ kind: "info", key: "escalated", text: event.ticket.ticket_id });
          break;
        case "tts_error":
          notify({ kind: "error", key: "ttsError" });
          break;
        case "turn_complete": {
          setPendingAction(event.pending_action);
          const id = assistantIdRef.current;
          const audio = player.takeRecording();
          if (id) {
            setMessages((all) =>
              all.map((m) =>
                m.id === id
                  ? { ...m, streaming: false, audio: audio.byteLength ? audio : undefined, voiceFallback: event.voice_fallback }
                  : m,
              ),
            );
          }
          if (event.voice_fallback) notify({ kind: "info", key: "voiceFallback" });
          break;
        }
        case "interrupted":
          busyRef.current = false;
          setMessages((all) => all.map((m) => (m.streaming ? { ...m, streaming: false } : m)));
          break;
        case "error":
          busyRef.current = false;
          notify({ kind: "error", text: event.message_ar });
          break;
        default:
          break;
      }
    },
    [notify, restingStatus],
  );

  // ─── Conversation lifecycle ──────────────────────────────────────────
  useEffect(() => {
    if (!conversationId) return;
    let cancelled = false;
    setStatus("connecting");
    setPendingAction(null);
    setLastLatencyMs(null);
    api
      .conversation(conversationId)
      .then((detail) => {
        if (cancelled) return;
        setMessages(detail.messages.map((m) => ({ id: newId(), role: m.role, text: m.text })));
        setPendingAction(detail.pending_action);
      })
      .catch((error: unknown) => {
        if (!cancelled) notify({ kind: "error", text: error instanceof ApiError ? error.messageAr : String(error) });
      });
    const session = new VoiceSession(conversationId, {
      onEvent: handleEvent,
      onAudio: (bytes) => playerRef.current!.enqueue(bytes),
      onOpenChange: (open) => setStatus(open ? restingStatus() : "offline"),
    });
    sessionRef.current = session;
    return () => {
      cancelled = true;
      session.close();
      playerRef.current?.stop();
      sessionRef.current = null;
    };
  }, [conversationId, handleEvent, notify, restingStatus]);

  // ─── Microphone + VAD ────────────────────────────────────────────────
  const bargeIn = useCallback(() => {
    const player = playerRef.current!;
    if (player.playing || busyRef.current) {
      player.stop();
      sessionRef.current?.interrupt();
      busyRef.current = false;
    }
  }, []);

  const startMic = useCallback(async () => {
    await playerRef.current!.unlock();
    if (!navigator.mediaDevices?.getUserMedia) {
      notify({ kind: "error", key: "micUnsupported" });
      return;
    }
    try {
      const vad = await MicVAD.new({
        model: "v5",
        baseAssetPath: "/vad/",
        onnxWASMBasePath: "/vad/",
        positiveSpeechThreshold: VAD_THRESHOLD,
        negativeSpeechThreshold: VAD_THRESHOLD - 0.15,
        redemptionMs: VAD_REDEMPTION_MS,
        preSpeechPadMs: 300,
        minSpeechMs: 250,
        getStream: () =>
          navigator.mediaDevices.getUserMedia({
            audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
          }),
        onFrameProcessed: (_probabilities, frame: Float32Array) => {
          let sum = 0;
          for (const v of frame) sum += v * v;
          micLevelRef.current = Math.min(1, Math.sqrt(sum / Math.max(1, frame.length)) * 8);
        },
        onSpeechRealStart: () => {
          bargeIn();
          setStatus("userSpeaking");
        },
        onVADMisfire: () => setStatus(playerRef.current!.playing ? "speaking" : restingStatus()),
        onSpeechEnd: (audio: Float32Array) => {
          speechEndAtRef.current = performance.now();
          if (sessionRef.current?.sendAudio(floatToPcm16(audio))) {
            busyRef.current = true;
            setStatus("processing");
          } else {
            notify({ kind: "error", key: "offline" });
            setStatus("offline");
          }
        },
      });
      vadRef.current = vad;
      await vad.start();
      micOnRef.current = true;
      setMicOn(true);
      if (!busyRef.current && !playerRef.current!.playing) setStatus("listening");
    } catch (error) {
      const denied = error instanceof DOMException && error.name === "NotAllowedError";
      notify({ kind: "error", key: denied ? "micDenied" : undefined, text: denied ? undefined : String(error) });
    }
  }, [bargeIn, notify, restingStatus]);

  const stopMic = useCallback(async () => {
    micOnRef.current = false;
    micLevelRef.current = 0;
    setMicOn(false);
    await vadRef.current?.destroy();
    vadRef.current = null;
    if (!busyRef.current && !playerRef.current!.playing) setStatus("idle");
  }, []);

  useEffect(
    () => () => {
      void vadRef.current?.destroy();
    },
    [],
  );

  // ─── User actions ────────────────────────────────────────────────────
  const sendText = useCallback(
    async (text: string) => {
      await playerRef.current!.unlock();
      bargeIn();
      speechEndAtRef.current = null; // typed turns are not part of the voice latency metric
      if (sessionRef.current?.sendText(text)) {
        setMessages((all) => [...all, { id: newId(), role: "user", text }]);
      } else notify({ kind: "error", key: "offline" });
    },
    [bargeIn, notify],
  );

  const confirm = useCallback(
    async (decision: "yes" | "no") => {
      await playerRef.current!.unlock();
      if (!sessionRef.current?.confirm(decision)) notify({ kind: "error", key: "offline" });
    },
    [notify],
  );

  const replay = useCallback((audio: Uint8Array) => playerRef.current!.playRecording(audio), []);

  /** Loudness for the voice orb: the agent's voice while it speaks, otherwise the mic. */
  const getLevel = useCallback((): number => {
    const player = playerRef.current!;
    return player.playing ? player.level() : micOnRef.current ? micLevelRef.current : 0;
  }, []);

  useEffect(() => {
    if (conversationId) api.setVoice(conversationId, voice).catch(() => undefined);
  }, [conversationId, voice]);

  return {
    status,
    messages,
    pendingAction,
    micOn,
    lastLatencyMs,
    notices,
    startMic,
    stopMic,
    sendText,
    confirm,
    replay,
    getLevel,
    stopPlayback: bargeIn,
  };
}
