"""Redis Queue helpers for job management."""

from __future__ import annotations

from typing import Any

import redis
from rq import Queue
from rq.job import Job

from api.config import settings


def get_queue() -> Queue:
    """Get Redis Queue instance."""
    redis_conn = redis.from_url(settings.redis_url)
    return Queue(connection=redis_conn)


def try_enqueue(
    func_path: str, payload: dict[str, Any], timeout: int = 300
) -> bool:
    """Try to enqueue a job to Redis Queue."""
    try:
        queue = get_queue()
        # Import function dynamically
        module_name, func_name = func_path.rsplit(".", 1)
        module = __import__(module_name, fromlist=[func_name])
        func = getattr(module, func_name)
        queue.enqueue(func, payload, job_timeout=timeout)
        return True
    except Exception:
        return False


def fetch_rq_job(job_id: str) -> dict[str, Any] | None:
    """Fetch job status from Redis Queue."""
    try:
        redis_conn = redis.from_url(settings.redis_url)
        job = Job.fetch(job_id, connection=redis_conn)
        return {
            "status": job.get_status(),
            "result": job.result if job.is_finished else None,
            "error": str(job.exc_info) if job.is_failed else None,
        }
    except Exception:
        return None
