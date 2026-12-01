export type Lang = "ar" | "en";

const STRINGS = {
  appSubtitle: { ar: "مساعد خدمة عملاء صوتي – سيرا للإلكترونيات", en: "Voice customer-service agent – Sira Electronics" },
  demoNotice: { ar: "شركة تجريبية خيالية لأغراض المشروع", en: "Fictional demo company for this project" },
  newConversation: { ar: "محادثة جديدة", en: "New conversation" },
  history: { ar: "المحادثات السابقة", en: "Conversation history" },
  noHistory: { ar: "لسه مفيش محادثات", en: "No conversations yet" },
  messages: { ar: "رسائل", en: "messages" },
  voice: { ar: "الصوت", en: "Voice" },
  preview: { ar: "اسمع", en: "Preview" },
  startTalking: { ar: "ابدأ الكلام", en: "Start talking" },
  stopListening: { ar: "إيقاف الميكروفون", en: "Stop microphone" },
  idle: { ar: "جاهز", en: "Ready" },
  listening: { ar: "بسمعك…", en: "Listening…" },
  userSpeaking: { ar: "بتتكلم…", en: "You're speaking…" },
  processing: { ar: "بفكر…", en: "Thinking…" },
  speaking: { ar: "سيرا بتتكلم – اتكلم عشان تقاطعها", en: "Sira is speaking – talk to interrupt" },
  offline: { ar: "غير متصل", en: "Disconnected" },
  connecting: { ar: "جاري الاتصال…", en: "Connecting…" },
  typePlaceholder: { ar: "أو اكتب رسالتك هنا…", en: "Or type your message…" },
  send: { ar: "إرسال", en: "Send" },
  you: { ar: "إنت", en: "You" },
  agent: { ar: "سيرا", en: "Sira" },
  replay: { ar: "إعادة تشغيل", en: "Replay" },
  emptyTitle: { ar: "أهلًا، أنا سيرا", en: "Hi, I'm Sira" },
  emptyBody: {
    ar: "دوس على الكرة واتكلم بالمصري أو بالفصحى، أو اختار سؤال من تحت.",
    en: "Tap the orb and speak Egyptian Arabic or MSA, or pick a question below.",
  },
  tryAsking: { ar: "جرّب تسأل", en: "Try asking" },
  typing: { ar: "سيرا بتكتب…", en: "Sira is typing…" },
  theme: { ar: "المظهر", en: "Theme" },
  theme_system: { ar: "حسب الجهاز", en: "System" },
  theme_light: { ar: "فاتح", en: "Light" },
  theme_dark: { ar: "داكن", en: "Dark" },
  stop: { ar: "إيقاف الصوت", en: "Stop audio" },
  sent: { ar: "تم الإرسال", en: "Sent" },
  close: { ar: "إغلاق", en: "Close" },
  confirmTitle: { ar: "محتاج موافقتك", en: "Your confirmation is needed" },
  confirmYes: { ar: "أيوه، كمّل", en: "Yes, go ahead" },
  confirmNo: { ar: "لا", en: "No" },
  kind_email: { ar: "إرسال إيميل", en: "Send an email" },
  kind_telegram: { ar: "إرسال رسالة تليجرام", en: "Send a Telegram message" },
  kind_cancel_order: { ar: "إلغاء الطلب", en: "Cancel the order" },
  escalated: { ar: "تم تحويلك لموظف – رقم التذكرة", en: "Escalated to a human – ticket" },
  latency: { ar: "زمن الاستجابة", en: "Response time" },
  latencyHint: {
    ar: "من نهاية كلامك لحد أول صوت من سيرا",
    en: "From the end of your speech to Sira's first sound",
  },
  settings: { ar: "الإعدادات", en: "Settings" },
  apiKey: { ar: "مفتاح الـ API (لو الخادم بيطلبه)", en: "API key (if the server requires one)" },
  save: { ar: "حفظ", en: "Save" },
  micDenied: { ar: "مفيش صلاحية للميكروفون. اسمح بيه من إعدادات المتصفح.", en: "Microphone permission denied. Allow it in the browser settings." },
  micUnsupported: { ar: "المتصفح ده مش بيدعم الميكروفون.", en: "This browser does not support the microphone." },
  serviceDegraded: { ar: "بعض الخدمات مش متاحة دلوقتي", en: "Some services are unavailable" },
  noSpeech: { ar: "ماسمعتش كلام واضح، جرب تاني.", en: "No clear speech detected, please try again." },
  ttsError: { ar: "تعذر تشغيل الصوت، الرد متاح كنص.", en: "Audio unavailable; the reply is shown as text." },
  voiceFallback: { ar: "استخدمنا صوت بديل مؤقتًا لتسريع الرد", en: "A backup voice was used to keep the reply fast" },
  languageToggle: { ar: "English", en: "العربية" },
} as const;

export type StringKey = keyof typeof STRINGS;

export function translate(lang: Lang, key: StringKey): string {
  return STRINGS[key][lang];
}

/** Example questions answered from the demo store's knowledge base. */
export const SUGGESTIONS: Record<Lang, string[]> = {
  ar: [
    "الشحن لإسكندرية بياخد قد إيه وبكام؟",
    "الأوردر NV-10234 وصل فين؟",
    "سياسة الاسترجاع إيه؟",
    "ينفع أقسّط؟",
  ],
  en: [
    "How long does shipping to Alexandria take?",
    "Where is order NV-10234?",
    "What is your return policy?",
    "Can I pay in installments?",
  ],
};
