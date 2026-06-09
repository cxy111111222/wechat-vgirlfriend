"""Redis RQ job queue with sync fallback for local dev."""

from __future__ import annotations

import uuid
from typing import Any

from api.config import settings

_jobs: dict[str, dict[str, Any]] = {}


def enqueue_blender_job(
    session_id: str,
    scene_dsl: dict[str, Any],
    base_blend: str | None = None,
    version: int | None = None,
) -> str:
    from api.services.session_store import session_store

    job_id = f"job_{uuid.uuid4().hex[:12]}"
    ver = version if version is not None else session_store.next_version(session_id)
    mode = scene_dsl.get("mode", "create") if isinstance(scene_dsl, dict) else "create"

    payload: dict[str, Any] = {
        "job_id": job_id,
        "session_id": session_id,
        "version": ver,
        "scene_dsl": scene_dsl,
        "base_blend_path": base_blend,
        "mode": mode,
        "status": "queued",
    }
    _jobs[job_id] = dict(payload)

    if settings.run_worker_sync:
        result = _run_sync(payload)
        _jobs[job_id] = {**_jobs[job_id], **result, "session_applied": True}
        return job_id

    if _try_enqueue_rq(payload):
        return job_id

    result = _run_sync(payload)
    _jobs[job_id] = {**_jobs[job_id], **result, "session_applied": True}
    return job_id


def _try_enqueue_rq(payload: dict[str, Any]) -> bool:
    try:
        from redis import Redis
        from rq import Queue

        conn = Redis.from_url(settings.redis_url, socket_connect_timeout=2)
        conn.ping()
        q = Queue("blender", connection=conn)
        q.enqueue(
            "worker.tasks.run_blender_job",
            payload,
            job_timeout=settings.job_timeout_sec,
            job_id=payload["job_id"],
        )
        return True
    except Exception:
        return False


def _run_sync(payload: dict[str, Any]) -> dict[str, Any]:
    from worker.tasks import run_blender_job

    return run_blender_job(payload)


def get_job(job_id: str) -> dict[str, Any] | None:
    local = _jobs.get(job_id)
    rq_data = _fetch_rq_job(job_id)

    if rq_data:
        merged = {**(local or {}), **rq_data}
        if merged.get("status") in ("done", "failed") and not merged.get("session_applied"):
            _apply_session_from_result(merged)
            merged["session_applied"] = True
            _jobs[job_id] = merged
        return merged

    return local


def _fetch_rq_job(job_id: str) -> dict[str, Any] | None:
    try:
        from redis import Redis
        from rq.job import Job

        conn = Redis.from_url(settings.redis_url, socket_connect_timeout=2)
        job = Job.fetch(job_id, connection=conn)
        status = job.get_status()
        out: dict[str, Any] = {"job_id": job_id, "status": _map_rq_status(status)}

        if job.is_finished and job.result:
            if isinstance(job.result, dict):
                out.update(job.result)
            out["status"] = "done"
        elif job.is_failed:
            out["status"] = "failed"
            out["error"] = str(job.exc_info or "Worker failed")[:1500]
        return out
    except Exception:
        return None


def _map_rq_status(status: str) -> str:
    mapping = {
        "queued": "queued",
        "started": "running",
        "deferred": "queued",
        "finished": "done",
        "failed": "failed",
        "stopped": "failed",
        "canceled": "failed",
    }
    return mapping.get(status, status)


def _apply_session_from_result(data: dict[str, Any]) -> None:
    from api.services.session_store import session_store

    session_id = data.get("session_id")
    version = data.get("version")
    if not session_id or not version:
        return

    if data.get("status") == "done":
        session_store.apply_job_result(
            session_id,
            int(version),
            status="done",
            preview_url=data.get("preview_url"),
            thumbnail_url=data.get("thumbnail_url"),
            glb_url=data.get("glb_url"),
            blend_url=data.get("blend_url"),
            triangle_count=data.get("triangle_count"),
            scene_summary=data.get("scene_summary"),
        )
    elif data.get("status") == "failed":
        session_store.apply_job_result(session_id, int(version), status="failed")


def update_job(job_id: str, **kwargs: Any) -> None:
    if job_id in _jobs:
        _jobs[job_id].update(kwargs)
