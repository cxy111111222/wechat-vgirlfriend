"""Avatar Studio voice profile routes."""

from __future__ import annotations

import asyncio
import shutil
from pathlib import Path

from fastapi import APIRouter, File, Form, UploadFile

from api.config import settings
from api.models.studio_schemas import VoicePlaybackPatch, VoiceProfileOut
from api.services import studio_db
from api.services.tts_service import build_speaker_id, check_gpt_sovits_available
from api.services.voice_clone_service import train_voice_profile

router = APIRouter(prefix="/api/v1/conversations", tags=["studio-voice"])


def _ext_from_upload(voice: UploadFile) -> str:
    filename = (voice.filename or "").lower()
    if filename.endswith(".wav"):
        return ".wav"
    if filename.endswith(".mp3"):
        return ".mp3"
    if filename.endswith(".m4a"):
        return ".m4a"
    ctype = (voice.content_type or "").lower()
    if "wav" in ctype:
        return ".wav"
    if "mpeg" in ctype or "mp3" in ctype:
        return ".mp3"
    if "m4a" in ctype or "mp4" in ctype:
        return ".m4a"
    return ".wav"


def _to_out(profile: dict) -> VoiceProfileOut:
    ref_path = profile.get("ref_audio_path")
    ref_url = None
    if isinstance(ref_path, str) and ref_path:
        p = Path(ref_path)
        if p.is_absolute():
            try:
                ref_url = f"/files/{p.relative_to(studio_db.db_path().parent).as_posix()}"
            except ValueError:
                ref_url = None
        else:
            ref_url = f"/files/{p.as_posix()}"
    return VoiceProfileOut(
        conversation_id=profile["conversation_id"],
        backend=profile.get("backend") or "edge",
        state=profile.get("state") or "pending",
        ref_audio_url=ref_url,
        speaker_id=profile.get("speaker_id"),
        error_code=profile.get("error_code"),
        updated_at=profile.get("updated_at") or studio_db.utc_now(),
    )


def _validate_ref_audio(path: Path) -> str | None:
    if not path.is_file():
        return "REF_AUDIO_MISSING"
    size = path.stat().st_size
    if size < 10_000:
        return "REF_AUDIO_TOO_SHORT"
    if size > 20_000_000:
        return "REF_AUDIO_TOO_LARGE"
    return None


@router.post("/{conversation_id}/voice-profile", response_model=VoiceProfileOut)
def upload_voice_profile(
    conversation_id: str,
    voice: UploadFile = File(...),
    prompt_text: str | None = Form(None),
) -> VoiceProfileOut:
    conv = studio_db.get_or_create_primary_conversation()
    conversation_id = conv["id"]
    ext = _ext_from_upload(voice)
    out = studio_db.voice_ref_path(conversation_id, ext=ext)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("wb") as f:
        shutil.copyfileobj(voice.file, f)

    ref_err = _validate_ref_audio(out)
    if ref_err:
        profile = studio_db.upsert_voice_profile(
            conversation_id,
            backend="gpt_sovits",
            state="failed",
            ref_audio_path=str(out.resolve()),
            speaker_id=None,
            prompt_text=prompt_text or settings.gpt_sovits_default_prompt_text,
            error_code=ref_err,
        )
        return _to_out(profile)

    speaker_id = build_speaker_id(conversation_id)
    prompt = (prompt_text or settings.gpt_sovits_default_prompt_text or "").strip()
    gpt_ok, gpt_error = check_gpt_sovits_available()
    if not gpt_ok:
        profile = studio_db.upsert_voice_profile(
            conversation_id,
            backend="gpt_sovits",
            state="failed",
            ref_audio_path=str(out.resolve()),
            speaker_id=speaker_id,
            prompt_text=prompt,
            error_code=gpt_error,
        )
        return _to_out(profile)

    async def _train() -> tuple[str, str | None, str | None]:
        return await train_voice_profile(
            conversation_id=conversation_id,
            speaker_id=speaker_id,
            ref_audio_path=str(out.resolve()),
        )

    try:
        state, trained_speaker_id, train_error = asyncio.run(_train())
    except RuntimeError:
        loop = asyncio.new_event_loop()
        try:
            state, trained_speaker_id, train_error = loop.run_until_complete(_train())
        finally:
            loop.close()

    profile = studio_db.upsert_voice_profile(
        conversation_id,
        backend="gpt_sovits",
        state=state,
        ref_audio_path=str(out.resolve()),
        speaker_id=trained_speaker_id or speaker_id,
        prompt_text=prompt,
        error_code=train_error,
    )
    return _to_out(profile)


@router.get("/{conversation_id}/voice-profile", response_model=VoiceProfileOut)
def get_voice_profile(conversation_id: str) -> VoiceProfileOut:
    conv = studio_db.get_or_create_primary_conversation()
    conversation_id = conv["id"]
    profile = studio_db.normalize_voice_profile(conversation_id)
    if profile is None:
        profile = {
            "conversation_id": conversation_id,
            "backend": "edge",
            "state": "pending",
            "ref_audio_path": None,
            "speaker_id": None,
            "error_code": None,
            "updated_at": studio_db.utc_now(),
        }
    return _to_out(profile)


@router.patch("/{conversation_id}/voice-playback")
def patch_voice_playback(conversation_id: str, body: VoicePlaybackPatch) -> dict:
    conv = studio_db.get_or_create_primary_conversation()
    conversation_id = conv["id"]
    updated = studio_db.update_conversation(conversation_id, voice_play_enabled=body.voice_play_enabled) or conv
    return {
        "conversation_id": conversation_id,
        "voice_play_enabled": bool(updated.get("voice_play_enabled")),
    }
