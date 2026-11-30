from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

VoiceId = Literal["female", "male"]


class CreateConversationRequest(BaseModel):
    voice: VoiceId | None = None


class ConversationOut(BaseModel):
    id: str
    created_at: str
    updated_at: str
    title: str | None = None
    voice: str
    message_count: int | None = None


class MessageOut(BaseModel):
    role: Literal["user", "assistant"]
    text: str
    created_at: str
    meta: dict[str, Any] | None = None


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]
    customer_profile: dict[str, Any] = Field(default_factory=dict)
    pending_action: dict[str, Any] | None = None


class TextTurnRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class ConfirmActionRequest(BaseModel):
    decision: Literal["yes", "no"]


class SetVoiceRequest(BaseModel):
    voice: VoiceId


class TurnResponse(BaseModel):
    turn_id: str | None = None
    transcript: str | None = None
    reply: str
    clauses: list[str]
    intent: str | None = None
    dialect: str | None = None
    pending_action: dict[str, Any] | None = None
    escalation: dict[str, Any] | None = None
    customer_profile: dict[str, Any] = Field(default_factory=dict)
    no_speech: bool = False
    errors: list[dict[str, Any]] = Field(default_factory=list)
    metrics: dict[str, float | None] = Field(default_factory=dict)
    voice: str | None = None
    audio_wav_base64: str | None = Field(
        default=None, description="Spoken reply as WAV (only with ?include_audio=true)"
    )


class VoiceOut(BaseModel):
    id: str
    gender: str
    label_ar: str
    label_en: str
    provider_voice: str
    locale: str


class SynthesizeRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    voice: VoiceId = "female"


class TranscriptionResponse(BaseModel):
    text: str
    provider: str
    model: str
    audio_seconds: float
    latency_ms: float
    no_speech: bool = False
