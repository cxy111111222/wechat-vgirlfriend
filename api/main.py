from pathlib import Path

from fastapi import FastAPI, Query, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from api.config import settings
from api.routes import (
    assets_router,
    avatar_router,
    conversations_router,
    jobs_router,
    openclaw_hooks_router,
    persona_router,
    sessions_router,
    studio_messages_router,
    voice_profile_router,
)
from api.services.asset_sync import run_background_sync
from api.services import studio_db
from api.ws.studio_hub import studio_hub

app = FastAPI(
    title="AI Scene 3D + Avatar Studio API",
    version="0.2.0",
    description="Scene DSL orchestration, Blender jobs, and Avatar Studio",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

work_dir = settings.work_root_path
work_dir.mkdir(parents=True, exist_ok=True)
app.mount("/files", StaticFiles(directory=str(work_dir)), name="files")

assets_dir = Path(settings.assets_root)
assets_dir.mkdir(parents=True, exist_ok=True)
app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets-static")

app.include_router(sessions_router)
app.include_router(jobs_router)
app.include_router(assets_router)
app.include_router(conversations_router)
app.include_router(studio_messages_router)
app.include_router(avatar_router)
app.include_router(openclaw_hooks_router)
app.include_router(persona_router)
app.include_router(voice_profile_router)


def _bootstrap_head_rig() -> None:
    import subprocess

    rig = Path(settings.head_rig_template_path)
    if rig.exists():
        return
    script = Path(__file__).resolve().parents[1] / "scripts" / "blender_create_head_rig.py"
    if not script.exists():
        return
    try:
        subprocess.run(
            [settings.resolved_blender_bin, "-b", "-P", str(script)],
            check=True,
            timeout=120,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except Exception as exc:
        print(f"head rig bootstrap skipped: {exc}")


@app.on_event("startup")
def _ensure_dirs() -> None:
    Path(settings.assets_root).mkdir(parents=True, exist_ok=True)
    (Path(settings.assets_root) / "library").mkdir(parents=True, exist_ok=True)
    (Path(settings.assets_root) / "head").mkdir(parents=True, exist_ok=True)
    (Path(settings.assets_root) / "head" / "rig_templates").mkdir(parents=True, exist_ok=True)
    _bootstrap_head_rig()
    settings.sessions_dir.mkdir(parents=True, exist_ok=True)
    studio_db.migrate()
    run_background_sync()


@app.get("/health")
def health() -> dict:
    from orchestrator.asset_catalog import asset_count, has_assets
    from worker.head_reconstruct import emoca_ready, emoca_status

    db_ok = studio_db.db_path().exists()
    emoca_diag = emoca_status()
    try:
        from worker.head_mesh_landmark import landmark_mesh_available

        head_recon = landmark_mesh_available()
    except Exception:
        head_recon = False
    try:
        from api.services.tts_service import gpt_sovits_status, tts_available

        tts_ok = tts_available()
        gpt_voice = gpt_sovits_status()
    except Exception:
        tts_ok = False
        gpt_voice = {"service_ok": False, "error_code": "TTS_CHECK_FAILED"}
    rig_path = Path(settings.head_rig_template_path)
    return {
        "status": "ok",
        "ok": True,
        "db": db_ok,
        "redis": False,
        "viewers": studio_hub.viewer_count,
        "blender_bin": settings.resolved_blender_bin,
        "asset_library": has_assets(),
        "asset_count": asset_count(),
        "head_reconstruction": bool(head_recon or emoca_ready()),
        "head_rig_template": rig_path.exists(),
        "emoca_configured": emoca_ready(),
        "emoca_weights_ok": bool(emoca_diag.get("weights_ok")),
        "emoca_available_stages": emoca_diag.get("available_stages") or [],
        "emoca_assets_ok": bool(emoca_diag.get("assets_ok")),
        "emoca_missing_assets": emoca_diag.get("missing_assets") or [],
        "default_pipeline": settings.default_head_pipeline,
        "emoca_timeout_sec": settings.emoca_timeout_sec,
        "emoca_model_stage": settings.emoca_model_stage,
        "tts": tts_ok,
        "gpt_sovits": gpt_voice,
    }


@app.websocket("/ws/studio")
async def websocket_studio(
    ws: WebSocket,
    conversation_id: str | None = Query(None),
) -> None:
    conv = None
    glb_url = settings.default_head_glb_url
    if conversation_id:
        conv = studio_db.get_conversation(conversation_id)
        if conv and conv.get("avatar_glb_url"):
            glb_url = conv["avatar_glb_url"]
        elif conversation_id and studio_db.head_glb_path(conversation_id).exists():
            glb_url = studio_db.head_glb_url(conversation_id)

    await studio_hub.connect(ws, conversation_id)
    import json

    await ws.send_text(
        json.dumps(
            {
                "event": "connection.ack",
                "payload": {
                    "active_conversation_id": conversation_id,
                    "glb_url": glb_url,
                },
            },
            ensure_ascii=False,
        )
    )
    try:
        while True:
            await ws.receive_text()
    except Exception:
        pass
    finally:
        await studio_hub.disconnect(ws)
