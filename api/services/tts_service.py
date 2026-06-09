"""Local TTS for Avatar Studio performances (GPT-SoVITS + edge fallback)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Coroutine
import uuid

from api.config import settings
from api.services import gpt_sovits_client, studio_db

DEFAULT_VOICE = "zh-CN-XiaoxiaoNeural"


@dataclass
class TtsResult:
    audio_url: str | None
    source: str
    error_code: str | None = None


def audio_dir() -> Path:
    p = settings.work_root_path / "audio"
    p.mkdir(parents=True, exist_ok=True)
    return p


def audio_url_for_message(message_id: str) -> str:
    return f"/files/audio/{message_id}.mp3"


def audio_path_for_message(message_id: str) -> Path:
    return audio_dir() / f"{message_id}.mp3"


def tts_available() -> bool:
    backend = (settings.tts_backend or "edge").strip().lower()
    if backend == "gpt_sovits":
        gpt_ok, _ = gpt_sovits_client.check_available()
        if gpt_ok:
            return True
    try:
        import edge_tts  # noqa: F401

        return True
    except ImportError:
        return False


def check_gpt_sovits_available() -> tuple[bool, str | None]:
    return gpt_sovits_client.check_available()


def gpt_sovits_status() -> dict[str, Any]:
    ok, err = gpt_sovits_client.check_available()
    return {
        "configured": (settings.tts_backend or "").strip().lower() == "gpt_sovits",
        "model_dir": str(gpt_sovits_client.model_dir()),
        "model_dir_ok": gpt_sovits_client.model_dir().exists(),
        "api_url": gpt_sovits_client.base_url(),
        "service_ok": ok,
        "error_code": err,
    }


def _edge_voice(lang: str) -> str:
    return DEFAULT_VOICE if lang.startswith("zh") else "en-US-JennyNeural"


async def _synthesize_edge_to_file(text: str, message_id: str, *, lang: str = "zh-CN") -> str | None:
    content = (text or "").strip()
    if not content:
        return None
    try:
        import edge_tts
    except ImportError:
        return None
    out = audio_path_for_message(message_id)
    try:
        comm = edge_tts.Communicate(content, _edge_voice(lang))
        await comm.save(str(out))
    except Exception:
        return None
    if not out.exists() or out.stat().st_size < 128:
        return None
    return audio_url_for_message(message_id)


def _sync_call(coro: Coroutine[Any, Any, str | None]) -> str | None:
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            import concurrent.futures

            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                return pool.submit(asyncio.run, coro).result()
        return loop.run_until_complete(coro)
    except RuntimeError:
        return asyncio.run(coro)


async def synthesize_to_file(text: str, message_id: str, *, lang: str = "zh-CN") -> str | None:
    return await _synthesize_edge_to_file(text, message_id, lang=lang)


def synthesize_sync(text: str, message_id: str, *, lang: str = "zh-CN") -> str | None:
    return _sync_call(synthesize_to_file(text, message_id, lang=lang))


def _resolve_ref_path(profile: dict) -> Path | None:
    raw = profile.get("ref_audio_path")
    if not isinstance(raw, str) or not raw.strip():
        return None
    p = Path(raw)
    if not p.is_absolute():
        p = settings.work_root_path / raw
    return p if p.is_file() else None


async def _synthesize_gpt_sovits_to_file(
    text: str,
    message_id: str,
    profile: dict,
    *,
    lang: str = "zh-CN",
) -> tuple[str | None, str | None]:
    ref = _resolve_ref_path(profile)
    if ref is None:
        return None, "REF_AUDIO_MISSING"

    wav_bytes, err = gpt_sovits_client.synthesize_wav(
        text,
        ref,
        prompt_text=profile.get("prompt_text"),
        lang=lang,
    )
    if not wav_bytes:
        return None, err or "GPT_SOVITS_SYNTH_FAILED"

    out = audio_path_for_message(message_id)
    if not gpt_sovits_client.wav_bytes_to_mp3(wav_bytes, out):
        # Browser can play wav; keep wav if ffmpeg missing
        wav_out = out.with_suffix(".wav")
        wav_out.write_bytes(wav_bytes)
        if wav_out.stat().st_size >= 128:
            return f"/files/audio/{message_id}.wav", None
        return None, "AUDIO_ENCODE_FAILED"
    return audio_url_for_message(message_id), None


async def synthesize_with_profile(
    text: str,
    conversation_id: str,
    message_id: str,
    *,
    lang: str = "zh-CN",
) -> TtsResult:
    content = (text or "").strip()
    if not content:
        return TtsResult(audio_url=None, source="none")

    profile = studio_db.normalize_voice_profile(conversation_id)
    backend = (settings.tts_backend or "edge").strip().lower()
    want_clone = backend == "gpt_sovits" and profile is not None and profile.get("state") == "ready"

    if want_clone:
        audio_url, synth_err = await _synthesize_gpt_sovits_to_file(
            content,
            message_id,
            profile,
            lang=lang,
        )
        if audio_url:
            studio_db.touch_voice_profile_error(conversation_id, error_code=None)
            return TtsResult(audio_url=audio_url, source="clone")
        studio_db.touch_voice_profile_error(conversation_id, error_code=synth_err)
        audio_url = await _synthesize_edge_to_file(content, message_id, lang=lang)
        if audio_url:
            return TtsResult(audio_url=audio_url, source="fallback", error_code=synth_err)
        return TtsResult(audio_url=None, source="none", error_code=synth_err or "EDGE_TTS_FAILED")

    audio_url = await _synthesize_edge_to_file(content, message_id, lang=lang)
    if audio_url:
        return TtsResult(audio_url=audio_url, source="edge")
    return TtsResult(audio_url=None, source="none", error_code="EDGE_TTS_FAILED")


def build_speaker_id(conversation_id: str) -> str:
    suffix = uuid.uuid4().hex[:6]
    return f"spk_{conversation_id[:8]}_{suffix}"
