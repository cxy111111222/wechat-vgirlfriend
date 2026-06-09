from fastapi import APIRouter, BackgroundTasks

from api.config import settings
from api.services.asset_sync import load_manifest, sync_polyhaven_library
from orchestrator.asset_catalog import asset_count, has_assets

router = APIRouter(prefix="/api/v1/assets", tags=["assets"])


@router.get("/status")
def asset_status() -> dict:
    manifest = load_manifest()
    return {
        "enabled": settings.asset_auto_sync,
        "has_library": has_assets(),
        "asset_count": asset_count(),
        "synced_at": manifest.get("synced_at"),
        "source": manifest.get("source"),
        "license": manifest.get("license"),
    }


@router.post("/sync")
def trigger_sync(background_tasks: BackgroundTasks, force: bool = True) -> dict:
    """手动触发 Poly Haven 同步（后台执行）。"""

    def _run() -> None:
        sync_polyhaven_library(force=force)

    background_tasks.add_task(_run)
    return {"status": "queued", "message": "Poly Haven sync started in background"}
