from fastapi import APIRouter, HTTPException

from api.models.schemas import (
    EnrichRequest,
    ExportRequest,
    GenerateRequest,
    JobResponse,
    SessionCreateResponse,
    SessionDetail,
    VersionInfo,
    VersionPreview,
)
from api.services.job_queue import enqueue_blender_job, get_job
from api.config import settings
from api.services.session_store import session_store
from orchestrator.pipeline import build_scene_dsl
from orchestrator.summary_context import enrich_scene_summary

router = APIRouter(prefix="/api/v1/sessions", tags=["sessions"])


@router.post("", response_model=SessionCreateResponse)
def create_session() -> SessionCreateResponse:
    record = session_store.create()
    return SessionCreateResponse(session_id=record.session_id)


@router.get("/{session_id}", response_model=SessionDetail)
def get_session(session_id: str) -> SessionDetail:
    record = _require_session(session_id)
    return SessionDetail(
        session_id=record.session_id,
        status=record.status,  # type: ignore[arg-type]
        current_version=record.current_version,
        versions=[VersionInfo(**v.__dict__) for v in record.versions],
        scene_summary=record.scene_summary,
    )


@router.post("/{session_id}/generate", response_model=JobResponse)
def generate_scene(session_id: str, body: GenerateRequest) -> JobResponse:
    record = _require_session(session_id)
    scene_dsl = build_scene_dsl(
        prompt=body.prompt,
        session_id=session_id,
        mode="create",
        scene_summary=None,
        reference_image_urls=body.reference_image_urls,
    )
    record.scene_dsl = scene_dsl
    record.status = "queued"
    session_store.update(record)

    version = session_store.next_version(session_id)
    job_id = enqueue_blender_job(session_id, scene_dsl, version=version)
    return JobResponse(job_id=job_id, status="queued")


@router.post("/{session_id}/enrich", response_model=JobResponse)
def enrich_scene(session_id: str, body: EnrichRequest) -> JobResponse:
    record = _require_session(session_id)
    if record.current_version < 1:
        raise HTTPException(400, "No base version; call generate first")

    scene_summary = enrich_scene_summary(
        record.scene_summary,
        session_id=session_id,
        version=record.current_version,
        work_root=settings.work_root_path,
    )
    if record.current_version >= 1:
        blend = settings.work_root_path / "sessions" / session_id / f"v{record.current_version}" / "scene.blend"
        if not blend.exists():
            raise HTTPException(400, f"Base blend missing for v{record.current_version}; regenerate first")

    scene_dsl = build_scene_dsl(
        prompt=body.prompt,
        session_id=session_id,
        mode="enrich",
        scene_summary=scene_summary,
        reference_image_urls=body.reference_image_urls,
    )
    record.scene_dsl = scene_dsl
    record.status = "queued"
    session_store.update(record)

    version = session_store.next_version(session_id)
    base_blend = _latest_blend_path(session_id, record.current_version)
    job_id = enqueue_blender_job(session_id, scene_dsl, base_blend=base_blend, version=version)
    return JobResponse(job_id=job_id, status="queued")


@router.get("/{session_id}/versions/{version}/preview", response_model=VersionPreview)
def get_version_preview(session_id: str, version: int) -> VersionPreview:
    record = _require_session(session_id)
    match = next((v for v in record.versions if v.version == version), None)
    if not match:
        raise HTTPException(404, f"Version {version} not found")
    return VersionPreview(session_id=session_id, version=version, **match.__dict__)


@router.post("/{session_id}/versions/{version}/export", response_model=JobResponse)
def export_version(session_id: str, version: int, body: ExportRequest) -> JobResponse:
    _require_session(session_id)
    # TODO: enqueue re-export job with format list
    job_id = enqueue_blender_job(
        session_id,
        {"mode": "export", "version": version, "formats": body.formats},
    )
    return JobResponse(job_id=job_id, status="queued")


def _require_session(session_id: str):
    record = session_store.get(session_id)
    if not record:
        raise HTTPException(404, "Session not found")
    return record


def _latest_blend_path(session_id: str, version: int) -> str | None:
    if version < 1:
        return None
    path = settings.work_root_path / "sessions" / session_id / f"v{version}" / "scene.blend"
    return str(path) if path.exists() else None
