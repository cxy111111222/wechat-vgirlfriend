"""GPT-SoVITS training flow: start job and wait for readiness."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import httpx

from api.config import settings


def _base_url() -> str:
    return (settings.gpt_sovits_api_url or "").strip().rstrip("/")


def _normalize_state(raw: str | None) -> str:
    s = (raw or "").strip().lower()
    if s in {"ready", "done", "success", "succeeded", "completed", "ok"}:
        return "ready"
    if s in {"failed", "error", "aborted", "cancelled"}:
        return "failed"
    return "pending"


def _extract_error(data: dict[str, Any]) -> str | None:
    for key in ("error_code", "error", "detail", "message", "msg"):
        val = data.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return None


def _extract_job_id(data: dict[str, Any]) -> str | None:
    for key in ("job_id", "task_id", "id", "train_id"):
        val = data.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return None


def _extract_speaker_id(data: dict[str, Any]) -> str | None:
    for key in ("speaker_id", "spk_id", "speaker", "speaker_name"):
        val = data.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return None


async def _start_training(
    client: httpx.AsyncClient,
    *,
    conversation_id: str,
    speaker_id: str,
    ref_audio_path: Path,
) -> tuple[str, str | None, str | None]:
    payload = {
        "conversation_id": conversation_id,
        "speaker_id": speaker_id,
        "ref_audio_path": str(ref_audio_path),
    }
    endpoints = (
        "/voice-profile/train",
        "/v1/voice-profile/train",
        "/train",
        "/v1/train",
        "/speaker/train",
        "/clone/train",
    )
    for endpoint in endpoints:
        try:
            resp = await client.post(f"{_base_url()}{endpoint}", json=payload)
        except Exception:
            continue
        if resp.status_code >= 400:
            continue
        data: dict[str, Any] = {}
        try:
            data = resp.json()
        except Exception:
            data = {}
        state = _normalize_state(str(data.get("state") or data.get("status") or "pending"))
        err = _extract_error(data)
        spk = _extract_speaker_id(data) or speaker_id
        if state == "ready":
            return "ready", spk, None
        if state == "failed":
            return "failed", None, err or "TRAIN_FAILED"
        job_id = _extract_job_id(data)
        if job_id:
            return "pending", job_id, None

    # Multipart fallback for services that expect the audio bytes.
    for endpoint in endpoints:
        try:
            files = {"voice": (ref_audio_path.name, ref_audio_path.read_bytes(), "audio/wav")}
            form_data = {"conversation_id": conversation_id, "speaker_id": speaker_id}
            resp = await client.post(f"{_base_url()}{endpoint}", data=form_data, files=files)
        except Exception:
            continue
        if resp.status_code >= 400:
            continue
        data = {}
        try:
            data = resp.json()
        except Exception:
            data = {}
        state = _normalize_state(str(data.get("state") or data.get("status") or "pending"))
        err = _extract_error(data)
        spk = _extract_speaker_id(data) or speaker_id
        if state == "ready":
            return "ready", spk, None
        if state == "failed":
            return "failed", None, err or "TRAIN_FAILED"
        job_id = _extract_job_id(data)
        if job_id:
            return "pending", job_id, None

    return "failed", None, "TRAIN_API_NOT_FOUND"


async def _poll_training(client: httpx.AsyncClient, *, job_id: str) -> tuple[str, str | None, str | None]:
    timeout_sec = max(20, int(settings.gpt_sovits_train_timeout_sec))
    interval_sec = max(0.5, float(settings.gpt_sovits_train_poll_interval_sec))
    loops = max(1, int(timeout_sec / interval_sec))
    for _ in range(loops):
        endpoints: tuple[tuple[str, str, dict[str, Any] | None], ...] = (
            ("GET", f"/voice-profile/train/{job_id}", None),
            ("GET", f"/v1/voice-profile/train/{job_id}", None),
            ("GET", f"/train/{job_id}", None),
            ("GET", f"/v1/train/{job_id}", None),
            ("POST", "/voice-profile/train/status", {"job_id": job_id}),
            ("POST", "/v1/voice-profile/train/status", {"job_id": job_id}),
            ("POST", "/train/status", {"job_id": job_id}),
            ("POST", "/v1/train/status", {"job_id": job_id}),
        )
        for method, endpoint, body in endpoints:
            try:
                if method == "GET":
                    resp = await client.get(f"{_base_url()}{endpoint}")
                else:
                    resp = await client.post(f"{_base_url()}{endpoint}", json=body or {})
            except Exception:
                continue
            if resp.status_code >= 400:
                continue
            try:
                data = resp.json()
            except Exception:
                data = {}
            state = _normalize_state(str(data.get("state") or data.get("status") or "pending"))
            err = _extract_error(data)
            spk = _extract_speaker_id(data)
            if state == "ready":
                return "ready", spk, None
            if state == "failed":
                return "failed", None, err or "TRAIN_FAILED"
        await asyncio.sleep(interval_sec)
    return "failed", None, "TRAIN_TIMEOUT"


async def train_voice_profile(
    *,
    conversation_id: str,
    speaker_id: str,
    ref_audio_path: str,
) -> tuple[str, str | None, str | None]:
    """Optional fine-tune API; zero-shot GPT-SoVITS v2 uses ref_audio_path at synth time."""
    path = Path(ref_audio_path)
    if not path.exists():
        return "failed", None, "REF_AUDIO_MISSING"
    base = _base_url()
    if not base:
        return "failed", None, "API_URL_MISSING"
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            start_state, token, err = await _start_training(
                client,
                conversation_id=conversation_id,
                speaker_id=speaker_id,
                ref_audio_path=path,
            )
            if start_state == "ready":
                return "ready", token or speaker_id, None
            if start_state == "failed" and err == "TRAIN_API_NOT_FOUND":
                # GPT-SoVITS api_v2: no train endpoint — zero-shot clone is supported.
                return "ready", speaker_id, None
            if start_state == "failed":
                return "failed", None, err or "TRAIN_START_FAILED"
            if not token:
                return "failed", None, "TRAIN_JOB_ID_MISSING"
            poll_state, trained_spk, poll_err = await _poll_training(client, job_id=token)
            if poll_state == "ready":
                return "ready", trained_spk or speaker_id, None
            if poll_err == "TRAIN_TIMEOUT":
                return "ready", speaker_id, None
            return "failed", None, poll_err or "TRAIN_FAILED"
    except Exception:
        return "failed", None, "TRAIN_SERVICE_UNAVAILABLE"
