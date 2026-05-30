"""Pydantic models for Avatar Studio API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class ConversationCreate(BaseModel):
    title: str | None = None
    channel: Literal["web", "wechat", "mixed"] = "web"
    peer_id: str | None = None


class ConversationOut(BaseModel):
    id: str
    title: str
    channel: str
    peer_id: str | None = None
    openclaw_session_key: str | None = None
    avatar_glb_url: str | None = None
    avatar_status: str
    voice_play_enabled: bool = True
    created_at: str
    updated_at: str


class ConversationPatch(BaseModel):
    title: str | None = None


class MessageOut(BaseModel):
    id: str
    conversation_id: str
    role: str
    content: str
    channel: str
    external_id: str | None = None
    media_url: str | None = None
    audio_url: str | None = None
    tts_source: str | None = None
    performance_json: dict[str, Any] | None = None
    created_at: str


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=8000)


class MessagePostResponse(BaseModel):
    user_msg: MessageOut
    assistant_msg: MessageOut | None = None
    job_id: str | None = None


class IngestMessage(BaseModel):
    role: Literal["user", "assistant", "system"]
    content: str
    channel: Literal["wechat", "web"] = "wechat"
    external_id: str | None = None
    media_url: str | None = None


class PerformancePayload(BaseModel):
    version: str = "1.0"
    utterance: dict[str, Any]
    performance: dict[str, Any]
    audio: dict[str, Any] | None = None


class IngestRequest(BaseModel):
    conversation_id: str | None = None
    openclaw_session_key: str | None = None
    messages: list[IngestMessage] = Field(default_factory=list)
    performance: PerformancePayload | dict[str, Any] | None = None


class AvatarJobResponse(BaseModel):
    job_id: str
    status: str = "queued"


class AvatarJobDetail(BaseModel):
    job_id: str
    status: str
    conversation_id: str | None = None
    head_glb_url: str | None = None
    thumb_url: str | None = None
    error_code: str | None = None


class PersonaReplaceRequest(BaseModel):
    contact: str = Field(min_length=1, max_length=120)
    deploy_skill_id: str = Field(default="weixin-human-chat", min_length=1, max_length=120)
    restart_gateway: bool = False


class PersonaReplaceResponse(BaseModel):
    ok: bool
    return_code: int
    command: str
    output: str


class PersonaScenePromptResponse(BaseModel):
    prompt: str
    skill_id: str
    skill_path: str
    mood: dict[str, str]


class VoiceProfileOut(BaseModel):
    conversation_id: str
    backend: str
    state: str
    ref_audio_url: str | None = None
    speaker_id: str | None = None
    error_code: str | None = None
    updated_at: str


class VoicePlaybackPatch(BaseModel):
    voice_play_enabled: bool
