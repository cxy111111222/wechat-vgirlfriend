from fastapi import APIRouter, HTTPException

from api.models.schemas import JobDetail
from api.models.studio_schemas import AvatarJobDetail
from api.services.job_queue import get_job
from api.services.studio_jobs import get_head_job
from api.services import studio_db

router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])


@router.get("/{job_id}")
def get_job_status(job_id: str):
    head = studio_db.get_avatar_job(job_id)
    if head or get_head_job(job_id):
        from api.routes.avatar import get_avatar_job_detail

        return get_avatar_job_detail(job_id)

    data = get_job(job_id)
    if not data:
        raise HTTPException(404, "Job not found")
    return JobDetail(
        job_id=job_id,
        status=data.get("status", "queued"),
        session_id=data.get("session_id"),
        version=data.get("version"),
        preview_url=data.get("preview_url"),
        thumbnail_url=data.get("thumbnail_url"),
        blend_url=data.get("blend_url"),
        glb_url=data.get("glb_url"),
        triangle_count=data.get("triangle_count"),
        cost_estimate_yuan=data.get("cost_estimate_yuan"),
        error=data.get("error"),
    )
