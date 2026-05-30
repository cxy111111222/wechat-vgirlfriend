"""Head avatar job queue (sync + RQ)."""

from __future__ import annotations

import threading
from typing import Any

from api.config import settings
from api.services.rq_helpers import fetch_rq_job, try_enqueue

_head_jobs: dict[str, dict[str, Any]] = {}


def enqueue_head_job(conversation_id: str, job_id: str, front_photo_path: str) -> str:
    payload = {
        "job_id": job_id,
        "conversation_id": conversation_id,
        "front_photo_path": front_photo_path,
        "status": "queued",
    }
    _head_jobs[job_id] = dict(payload)

    if settings.run_worker_sync:
        thread = threading.Thread(
            target=_run_sync_background,
            args=(job_id, payload),
            daemon=True,
            name=f"head-job-{job_id[:8]}",
        )
        thread.start()
        return job_id

    if try_enqueue("worker.tasks.run_head_job", payload, timeout=max(settings.job_timeout_sec, 300)):
        return job_id

    thread = threading.Thread(
        target=_run_sync_background,
        args=(job_id, payload),
        daemon=True,
        name=f"head-job-{job_id[:8]}",
    )
    thread.start()
    return job_id


def _run_sync_background(job_id: str, payload: dict[str, Any]) -> None:
    try:
        result = _run_sync(payload)
        _head_jobs[job_id] = {**_head_jobs.get(job_id, {}), **payload, **result}
    except Exception as exc:
        _head_jobs[job_id] = {
            **_head_jobs.get(job_id, {}),
            **payload,
            "status": "failed",
            "error_code": "WORKER_CRASH",
            "error": str(exc)[:500],
        }


def get_head_job(job_id: str) -> dict[str, Any] | None:
    local = _head_jobs.get(job_id)
    rq = fetch_rq_job(job_id)
    if rq:
        merged = {**(local or {}), **rq}
        _head_jobs[job_id] = merged
        return merged
    return local


def _run_sync(payload: dict[str, Any]) -> dict[str, Any]:
    from worker.tasks import run_head_job

    return run_head_job(payload)
