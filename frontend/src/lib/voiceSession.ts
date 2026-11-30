import { socketUrl } from "./api";

/** Server → client JSON events (see docs/API.md). */
export type ServerEvent =
  | { type: "ready"; conversation_id: string }
  | { type: "state"; state: "processing" | "idle"; turn_id?: string }
  | { type: "transcript"; text: string; turn_id: string }
  | { type: "no_speech"; turn_id: string }
  | { type: "text_delta"; text: string }
  | { type: "clause"; index: number; text: string }
  | { type: "tool_call"; name: string }
  | { type: "pending_action"; action: import("./api").PendingAction }
  | { type: "action_result"; action_id: string; status: string }
  | { type: "escalated"; ticket: { ticket_id: string } }
  | { type: "final"; text: string; issues: string[] }
  | { type: "audio_start"; index: number; sample_rate: number }
  | { type: "audio_end"; index: number }
  | { type: "tts_error"; code: string }
  | { type: "turn_complete"; metrics: Record<string, number | null>; voice: string | null;
      voice_fallback: boolean; pending_action: import("./api").PendingAction | null;
      intent: string | null; dialect: string | null }
  | { type: "interrupted" }
  | { type: "error"; code: string; message_ar: string }
  | { type: "pong" };

export interface SessionHandlers {
  onEvent: (event: ServerEvent) => void;
  onAudio: (bytes: ArrayBuffer) => void;
  onOpenChange: (open: boolean) => void;
}

/**
 * One WebSocket per conversation, with automatic reconnection (exponential
 * backoff, max 10 s) and a keep-alive ping.
 */
export class VoiceSession {
  private ws: WebSocket | null = null;
  private closed = false;
  private retry = 0;
  private pingTimer: number | undefined;

  constructor(
    readonly conversationId: string,
    private readonly handlers: SessionHandlers,
  ) {
    this.connect();
  }

  private connect(): void {
    const ws = new WebSocket(socketUrl(this.conversationId));
    ws.binaryType = "arraybuffer";
    this.ws = ws;
    ws.onopen = () => {
      this.retry = 0;
      this.handlers.onOpenChange(true);
      this.pingTimer = window.setInterval(() => this.sendJson({ type: "ping" }), 25_000);
    };
    ws.onmessage = (message) => {
      if (message.data instanceof ArrayBuffer) this.handlers.onAudio(message.data);
      else this.handlers.onEvent(JSON.parse(message.data as string) as ServerEvent);
    };
    ws.onclose = (event) => {
      window.clearInterval(this.pingTimer);
      this.handlers.onOpenChange(false);
      // 4401/4404: auth or unknown conversation; retrying will not help.
      if (this.closed || event.code === 4401 || event.code === 4404) return;
      const delay = Math.min(10_000, 500 * 2 ** this.retry++);
      window.setTimeout(() => !this.closed && this.connect(), delay);
    };
  }

  get isOpen(): boolean {
    return this.ws?.readyState === WebSocket.OPEN;
  }

  private sendJson(payload: object): boolean {
    if (!this.isOpen) return false;
    this.ws!.send(JSON.stringify(payload));
    return true;
  }

  sendText(text: string): boolean {
    return this.sendJson({ type: "user_text", text });
  }

  sendAudio(pcm16: ArrayBuffer): boolean {
    if (!this.isOpen) return false;
    this.ws!.send(pcm16);
    return true;
  }

  interrupt(): void {
    this.sendJson({ type: "interrupt" });
  }

  confirm(decision: "yes" | "no"): boolean {
    return this.sendJson({ type: "confirm_action", decision });
  }

  reportMetrics(metrics: Record<string, number>): void {
    this.sendJson({ type: "client_metrics", ...metrics });
  }

  close(): void {
    this.closed = true;
    window.clearInterval(this.pingTimer);
    this.ws?.close();
  }
}
