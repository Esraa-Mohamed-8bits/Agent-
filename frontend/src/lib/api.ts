/** REST client for the FastAPI backend (same origin; Vite proxies in development). */

export type VoiceId = "female" | "male";

export interface Voice {
  id: VoiceId;
  gender: string;
  label_ar: string;
  label_en: string;
  provider_voice: string;
  locale: string;
}

export interface ConversationSummary {
  id: string;
  created_at: string;
  updated_at: string;
  title: string | null;
  voice: VoiceId;
  message_count?: number | null;
}

export interface StoredMessage {
  role: "user" | "assistant";
  text: string;
  created_at: string;
  meta: Record<string, unknown> | null;
}

export interface ConversationDetail extends ConversationSummary {
  messages: StoredMessage[];
  customer_profile: Record<string, unknown>;
  pending_action: PendingAction | null;
}

export interface PendingAction {
  id: string;
  kind: "email" | "telegram" | "cancel_order";
  payload: Record<string, unknown>;
}

export interface Readiness {
  status: "ready" | "degraded";
  services: Record<string, boolean>;
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    readonly messageAr: string,
  ) {
    super(code);
  }
}

const API_KEY_STORAGE = "sira.apiKey";

/** Random id for this browser: keeps its conversation history separate from other visitors'. */
let cachedClientId: string | null = null;
export function clientId(): string {
  if (cachedClientId) return cachedClientId;
  let id: string | null = null;
  try {
    id = localStorage.getItem("sira.clientId");
  } catch {
    /* storage unavailable: a per-page id still works, history lasts for this visit */
  }
  if (!id) {
    id = crypto.randomUUID?.() ?? `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}-${Math.random().toString(36).slice(2)}`;
    try {
      localStorage.setItem("sira.clientId", id);
    } catch {
      /* ignore */
    }
  }
  cachedClientId = id;
  return id;
}

export function getApiKey(): string {
  try {
    return localStorage.getItem(API_KEY_STORAGE) ?? "";
  } catch {
    return "";
  }
}

export function setApiKey(value: string): void {
  try {
    if (value) localStorage.setItem(API_KEY_STORAGE, value);
    else localStorage.removeItem(API_KEY_STORAGE);
  } catch {
    /* storage unavailable: key lives for this page only */
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  const key = getApiKey();
  if (key) headers.set("X-API-Key", key);
  headers.set("X-Client-Id", clientId());
  const response = await fetch(path, { ...init, headers });
  if (!response.ok) {
    let code = `http_${response.status}`;
    let messageAr = "حصلت مشكلة في الاتصال بالخادم.";
    try {
      const body = await response.json();
      code = body?.error?.code ?? code;
      messageAr = body?.error?.message_ar ?? messageAr;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(response.status, code, messageAr);
  }
  return response.json() as Promise<T>;
}

export const api = {
  readiness: () => request<Readiness>("/health/ready"),
  voices: () => request<Voice[]>("/api/v1/voices"),
  conversations: () => request<ConversationSummary[]>("/api/v1/conversations?limit=50"),
  conversation: (id: string) => request<ConversationDetail>(`/api/v1/conversations/${id}`),
  createConversation: (voice: VoiceId) =>
    request<ConversationSummary>("/api/v1/conversations", {
      method: "POST",
      body: JSON.stringify({ voice }),
    }),
  setVoice: (id: string, voice: VoiceId) =>
    request<ConversationSummary>(`/api/v1/conversations/${id}/voice`, {
      method: "PUT",
      body: JSON.stringify({ voice }),
    }),
  // ?v= skips copies cached before previews used the pronunciation lexicon.
  previewUrl: (voice: VoiceId) => `/api/v1/voices/${voice}/preview?v=2`,
};

export function socketUrl(conversationId: string): string {
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  const key = getApiKey();
  const query = key ? `?api_key=${encodeURIComponent(key)}` : "";
  return `${scheme}://${location.host}/ws/conversations/${conversationId}${query}`;
}
