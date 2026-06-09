"""GPT-SoVITS api_v2 client (zero-shot ref_audio_path)."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import httpx

from api.config import settings


def model_dir() -> Path:
    return Path(settings.gpt_sovits_model_dir or "")


def ffmpeg_bin() -> str:
    custom = (getattr(settings, "gpt_sovits_ffmpeg", None) or "").strip()
    if custom and Path(custom).is_file():
        return custom
    bundled = model_dir() / "ffmpeg.exe"
    if bundled.is_file():
        return str(bundled)
    return "ffmpeg"


def base_url() -> str:
    return (settings.gpt_sovits_api_url or "").strip().rstrip("/")


def check_available() -> tuple[bool, str | None]:
    if not model_dir().exists():
        return False, "MODEL_DIR_MISSING"
    url = base_url()
    if not url:
        return False, "API_URL_MISSING"
    for path in ("/docs", "/openapi.json", "/"):
        try:
            resp = httpx.get(f"{url}{path}", timeout=3.0)
            if resp.status_code < 500:
                return True, None
        except Exception:
            continue
    return False, "SERVICE_UNAVAILABLE"


def build_tts_payload(
    text: str,
    ref_audio_path: Path,
    *,
    prompt_text: str | None = None,
    lang: str = "zh-CN",
) -> dict[str, Any]:
    text_lang = "zh" if lang.startswith("zh") else "en"
    prompt = (prompt_text or settings.gpt_sovits_default_prompt_text or "").strip()
    prompt_lang = (settings.gpt_sovits_prompt_lang or text_lang).strip() or text_lang
    return {
        "text": text,
        "text_lang": text_lang,
        "ref_audio_path": str(ref_audio_path.resolve()),
        "prompt_text": prompt,
        "prompt_lang": prompt_lang,
        "text_split_method": "cut5",
        "batch_size": 1,
        "media_type": "wav",
        "streaming_mode": False,
    }


def synthesize_wav(
    text: str,
    ref_audio_path: Path,
    *,
    prompt_text: str | None = None,
    lang: str = "zh-CN",
    timeout_sec: float = 90.0,
) -> tuple[bytes | None, str | None]:
    content = (text or "").strip()
    if not content:
        return None, "EMPTY_TEXT"
    if not ref_audio_path.is_file():
        return None, "REF_AUDIO_MISSING"

    ok, err = check_available()
    if not ok:
        return None, err

    payload = build_tts_payload(content, ref_audio_path, prompt_text=prompt_text, lang=lang)
    url = f"{base_url()}/tts"
    try:
        with httpx.Client(timeout=timeout_sec) as client:
            resp = client.post(url, json=payload)
    except Exception:
        return None, "SERVICE_UNAVAILABLE"

    if resp.status_code >= 400:
        detail = resp.text[:300] if resp.text else f"HTTP_{resp.status_code}"
        return None, f"GPT_SOVITS_HTTP_{resp.status_code}:{detail}"

    body = resp.content or b""
    if len(body) < 128:
        return None, "GPT_SOVITS_EMPTY_AUDIO"
    if body[:4] == b"RIFF" or body[:3] == b"ID3" or "audio" in (resp.headers.get("content-type") or "").lower():
        return body, None
    return None, "GPT_SOVITS_BAD_AUDIO"


def wav_bytes_to_mp3(wav_bytes: bytes, mp3_path: Path) -> bool:
    mp3_path.parent.mkdir(parents=True, exist_ok=True)
    wav_path = mp3_path.with_suffix(".wav")
    wav_path.write_bytes(wav_bytes)
    cmd = [
        ffmpeg_bin(),
        "-y",
        "-i",
        str(wav_path),
        "-ac",
        "1",
        "-ar",
        "24000",
        "-b:a",
        "128k",
        str(mp3_path),
    ]
    try:
        proc = subprocess.run(
            cmd,
            check=True,
            capture_output=True,
            timeout=60,
        )
        ok = mp3_path.is_file() and mp3_path.stat().st_size >= 128
        wav_path.unlink(missing_ok=True)
        return ok and proc.returncode == 0
    except Exception:
        return False
