from typing import Any, Literal

from pydantic import BaseModel, Field


class ExportOptions(BaseModel):
    formats: list[Literal["glb", "fbx", "blend"]] = ["glb"]
    animations: bool = True


class GenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=2000)
    reference_image_urls: list[str] = []
    export: ExportOptions = ExportOptions()


class EnrichRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=2000)
    reference_image_urls: list[str] = []
    export: ExportOptions = ExportOptions()


class ExportRequest(BaseModel):
    formats: list[Literal["glb", "fbx", "blend"]] = ["glb"]
    animations: bool = True


class SessionCreateResponse(BaseModel):
    session_id: str


class JobResponse(BaseModel):
    job_id: str
    status: Literal["queued", "running", "done", "failed"]


class VersionInfo(BaseModel):
    version: int
    preview_url: str | None = None
    thumbnail_url: str | None = None
    glb_url: str | None = None
    blend_url: str | None = None
    triangle_count: int | None = None
    created_at: str | None = None


class SessionDetail(BaseModel):
    session_id: str
    status: Literal["idle", "queued", "running", "done", "failed"]
    current_version: int = 0
    versions: list[VersionInfo] = []
    scene_summary: dict[str, Any] | None = None


class VersionPreview(BaseModel):
    session_id: str
    version: int
    preview_url: str | None = None
    thumbnail_url: str | None = None
    glb_url: str | None = None
    blend_url: str | None = None


class JobDetail(JobResponse):
    session_id: str | None = None
    version: int | None = None
    preview_url: str | None = None
    thumbnail_url: str | None = None
    blend_url: str | None = None
    glb_url: str | None = None
    triangle_count: int | None = None
    cost_estimate_yuan: float | None = None
    error: str | None = None
