"""Avatar Studio — photo upload + head job."""

from __future__ import annotations

import shutil
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile

from api.config import settings
from api.models.studio_schemas import AvatarJobDetail, AvatarJobResponse
from api.services import studio_db
from api.services.studio_jobs import enqueue_head_job, get_head_job
from api.ws.studio_hub import studio_hub

router = APIRouter(prefix="/api/v1/conversations", tags=["studio-avatar"])


@router.post("/{conversation_id}/avatar-from-photo", response_model=AvatarJobResponse)
async def avatar_from_photo(
    conversation_id: str,
    front: UploadFile = File(...),
    side: UploadFile | None = File(None),
) -> AvatarJobResponse:
    conv = studio_db.get_or_create_primary_conversation()
    conversation_id = conv["id"]

    if not front.content_type or not front.content_type.startswith("image/"):
        raise HTTPException(400, "front must be an image")

    inp = studio_db.conversation_dir(conversation_id) / "input"
    inp.mkdir(parents=True, exist_ok=True)
    front_path = inp / "front.jpg"
    with front_path.open("wb") as f:
        shutil.copyfileobj(front.file, f)

    if side and side.filename:
        side_path = inp / "side.jpg"
        with side_path.open("wb") as f:
            shutil.copyfileobj(side.file, f)

    job_row = studio_db.create_avatar_job(conversation_id, front_photo_path=str(front_path))
    job_id = job_row["id"]
    enqueue_head_job(conversation_id, job_id, str(front_path))

    await studio_hub.broadcast(
        "conversation.updated",
        {"id": conversation_id, "title": conv["title"], "avatar_status": "queued"},
    )
    return AvatarJobResponse(job_id=job_id, status="queued")


def get_avatar_job_detail(job_id: str) -> AvatarJobDetail:
    row = studio_db.get_avatar_job(job_id)
    hq = get_head_job(job_id) or {}
    if not row and not hq:
        raise HTTPException(404, "Job not found")
    status = hq.get("status") or (row or {}).get("status") or "queued"
    return AvatarJobDetail(
        job_id=job_id,
        status=status,
        conversation_id=(row or hq).get("conversation_id"),
        head_glb_url=(row or {}).get("head_glb_url") or hq.get("head_glb_url"),
        thumb_url=(row or {}).get("thumb_url") or hq.get("thumb_url"),
        error_code=(row or {}).get("error_code") or hq.get("error_code"),
    )
