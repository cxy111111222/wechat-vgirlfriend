"""RQ task: run Blender subprocess and write versioned outputs."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from api.config import settings
from api.services.session_store import session_store

ROOT = Path(__file__).resolve().parents[1]


def _file_url(session_id: str, version: int, filename: str) -> str:
    return f"/files/sessions/{session_id}/v{version}/{filename}"


def _merge_scene_summary(session_id: str, version: int, new_summary: dict[str, Any]) -> dict[str, Any]:
    prev_path = settings.work_root_path / "sessions" / session_id / f"v{version - 1}" / "scene.json"
    if not prev_path.exists():
        return new_summary
    prev = json.loads(prev_path.read_text(encoding="utf-8"))
    prev_ops = prev.get("operations", [])
    new_ops = new_summary.get("operations", [])
    species = list(dict.fromkeys((prev.get("species") or []) + (new_summary.get("species") or [])))
    kinds = list(dict.fromkeys((prev.get("kinds") or prev.get("species") or []) + (new_summary.get("kinds") or new_summary.get("species") or [])))
    inv = new_summary.get("inventory")
    if not inv:
        inv = dict(prev.get("inventory") or {})
    return {
        **new_summary,
        "version": version,
        "operations": prev_ops + new_ops,
        "species": species,
        "kinds": kinds,
        "inventory": inv,
        "environment": new_summary.get("environment") or prev.get("environment"),
        "curve_ids": new_summary.get("curve_ids") or prev.get("curve_ids", []),
        "locked_ids": new_summary.get("locked_ids") or prev.get("locked_ids", []),
        "object_count": new_summary.get("object_count", prev.get("object_count")),
        "triangle_count": new_summary.get("triangle_count", prev.get("triangle_count")),
    }


def run_blender_job(payload: dict[str, Any]) -> dict[str, Any]:
    job_id = payload["job_id"]
    session_id = payload["session_id"]
    version = int(payload.get("version") or session_store.next_version(session_id))
    scene_dsl = payload.get("scene_dsl") or {}

    if scene_dsl.get("mode") == "export":
        return {"job_id": job_id, "status": "failed", "error": "Export-only jobs not implemented yet"}

    out_dir = settings.work_root_path / "sessions" / session_id / f"v{version}"
    out_dir.mkdir(parents=True, exist_ok=True)

    base_blend = payload.get("base_blend_path")
    if base_blend and not Path(base_blend).is_absolute():
        base_blend = str(settings.work_root_path / base_blend)
    elif scene_dsl.get("mode") == "enrich" and not base_blend:
        prev = settings.work_root_path / "sessions" / session_id / f"v{version - 1}" / "scene.blend"
        if not prev.exists():
            return _fail(
                job_id,
                session_id,
                version,
                f"enrich requires v{version - 1}/scene.blend — generate a base scene first",
            )
        base_blend = str(prev)

    job_json = out_dir / "job.json"
    job_json.write_text(
        json.dumps(
            {
                "session_id": session_id,
                "version": version,
                "base_blend_path": base_blend,
                "scene_dsl": scene_dsl,
                "output_dir": str(out_dir),
                "assets_root": str(Path(settings.assets_root).resolve()),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    session_store.apply_job_result(session_id, version, status="running")

    script = ROOT / "worker" / "run_scene_dsl.py"
    empty_scene = Path(settings.assets_root) / "empty_scene.blend"
    blend_input = base_blend if base_blend and Path(base_blend).exists() else None

    if not blend_input:
        if not empty_scene.exists():
            _bootstrap_empty_scene(settings.resolved_blender_bin)
        if not empty_scene.exists():
            return _fail(
                job_id,
                session_id,
                version,
                "missing empty_scene.blend — set BLENDER_BIN and run scripts/blender_create_empty_scene.py",
            )
        blend_input = str(empty_scene)

    log_path = out_dir / "job.log"

    cmd = [
        settings.resolved_blender_bin,
        "-b",
        blend_input,
        "-P",
        str(script),
        "--",
        str(job_json),
    ]

    try:
        proc = subprocess.run(
            cmd,
            check=True,
            timeout=settings.job_timeout_sec,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(ROOT),
        )
        log_path.write_text(
            (proc.stdout or "") + "\n--- stderr ---\n" + (proc.stderr or ""),
            encoding="utf-8",
        )
        if proc.stdout:
            print(proc.stdout[-2000:])
    except FileNotFoundError:
        return _fail(
            job_id,
            session_id,
            version,
            f"Blender not found: {settings.resolved_blender_bin}. Set BLENDER_BIN in .env",
        )
    except subprocess.TimeoutExpired:
        return _fail(job_id, session_id, version, "Blender job timed out")
    except subprocess.CalledProcessError as e:
        err = (e.stderr or e.stdout or str(e))[-1500:]
        log_path.write_text(err, encoding="utf-8")
        return _fail(job_id, session_id, version, err, log_path=log_path)

    preview = out_dir / "preview.glb"
    if not preview.exists() or preview.stat().st_size < 100:
        return _fail(job_id, session_id, version, "preview.glb missing or empty after Blender run")

    scene_summary = None
    summary_path = out_dir / "scene.json"
    if summary_path.exists():
        scene_summary = json.loads(summary_path.read_text(encoding="utf-8"))
        if version > 1:
            scene_summary = _merge_scene_summary(session_id, version, scene_summary)

    result = {
        "job_id": job_id,
        "status": "done",
        "session_id": session_id,
        "version": version,
        "preview_url": _file_url(session_id, version, "preview.glb"),
        "thumbnail_url": _file_url(session_id, version, "thumb.png") if (out_dir / "thumb.png").exists() else None,
        "glb_url": _file_url(session_id, version, "scene.glb"),
        "blend_url": _file_url(session_id, version, "scene.blend"),
        "triangle_count": scene_summary.get("triangle_count") if scene_summary else None,
        "scene_summary": scene_summary,
        "log_url": _file_url(session_id, version, "job.log") if log_path.exists() else None,
    }

    session_store.apply_job_result(
        session_id,
        version,
        status="done",
        preview_url=result["preview_url"],
        thumbnail_url=result["thumbnail_url"],
        glb_url=result["glb_url"],
        blend_url=result["blend_url"],
        triangle_count=result.get("triangle_count"),
        scene_summary=scene_summary,
    )
    return result


def _fail(
    job_id: str,
    session_id: str,
    version: int,
    error: str,
    log_path: Path | None = None,
) -> dict[str, Any]:
    session_store.apply_job_result(session_id, version, status="failed")
    out: dict[str, Any] = {
        "job_id": job_id,
        "status": "failed",
        "session_id": session_id,
        "version": version,
        "error": error,
    }
    if log_path and log_path.exists():
        out["log_url"] = f"/files/sessions/{session_id}/v{version}/job.log"
    return out


def _bootstrap_empty_scene(blender_bin: str) -> None:
    script = ROOT / "scripts" / "blender_create_empty_scene.py"
    if not script.exists():
        return
    try:
        subprocess.run(
            [blender_bin, "-b", "-P", str(script)],
            check=True,
            timeout=120,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(ROOT),
        )
    except Exception as exc:
        print(f"bootstrap empty_scene failed: {exc}", file=sys.stderr)


def run_head_job(payload: dict[str, Any]) -> dict[str, Any]:
    """Photo → head.glb for Avatar Studio."""
    from api.services import studio_db
    from api.ws.studio_hub import studio_hub
    from worker.face_preprocess import FacePreprocessError, preprocess_face
    from worker.head_reconstruct import reconstruct_head
    from worker.texture_enhance import enhance_texture

    job_id = payload["job_id"]
    conversation_id = payload["conversation_id"]
    front_path = Path(payload["front_photo_path"])

    studio_db.update_avatar_job(job_id, status="running")
    out_dir = studio_db.conversation_dir(conversation_id) / "jobs" / job_id / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    preprocess_dir = out_dir.parent / "preprocess"
    aligned_front = preprocess_dir / "aligned.jpg"
    actual_pipeline = "photo_head_emoca"
    try:
        preprocess_face(front_path, preprocess_dir)
    except FacePreprocessError as exc:
        err = exc.code
        studio_db.update_avatar_job(
            job_id, status="failed", error_code=err, finished_at=studio_db.utc_now()
        )
        studio_db.update_conversation(conversation_id, avatar_status="failed")
        return {"job_id": job_id, "status": "failed", "error_code": err, "conversation_id": conversation_id}
    except Exception:
        err = "NO_FACE"
        studio_db.update_avatar_job(
            job_id, status="failed", error_code=err, finished_at=studio_db.utc_now()
        )
        studio_db.update_conversation(conversation_id, avatar_status="failed")
        return {"job_id": job_id, "status": "failed", "error_code": err, "conversation_id": conversation_id}

    head_dest = studio_db.head_glb_path(conversation_id)
    thumb_dest = studio_db.conversation_dir(conversation_id) / "thumb.png"

    prefer = settings.normalized_head_pipeline_prefer
    if prefer == "auto" and not settings.head_use_emoca_default:
        prefer = "bust"
    recon_dir = out_dir.parent / "recon"
    recon_dir.mkdir(parents=True, exist_ok=True)
    recon = reconstruct_head(aligned_front, recon_dir, prefer=prefer)
    actual_pipeline = recon.pipeline
    if recon.error_code or not recon.mesh_obj:
        code = recon.error_code or "MISSING_DEPS"
        studio_db.update_avatar_job(
            job_id,
            status="failed",
            error_code=code,
            pipeline=actual_pipeline,
            finished_at=studio_db.utc_now(),
        )
        studio_db.update_conversation(conversation_id, avatar_status="failed")
        return {"job_id": job_id, "status": "failed", "error_code": code, "conversation_id": conversation_id}

    # EMOCA: keep mesh.png + mesh_normals.png on the imported FLAME UV layout.
    emoca_uv_tex = recon_dir / "mesh.png"
    emoca_normal_tex = recon_dir / "mesh_normals.png"
    if recon.pipeline == "photo_head_emoca" and emoca_uv_tex.exists():
        texture_path = emoca_uv_tex
    else:
        texture_path = enhance_texture(
            aligned_front,
            recon.mesh_obj,
            recon_dir,
            size=1024,
            photo_projection=True,
        )
    normal_path = (
        emoca_normal_tex
        if recon.pipeline == "photo_head_emoca" and emoca_normal_tex.exists()
        else recon.normal_path
    )
    if recon.meta_path and recon.meta_path.exists():
        try:
            meta = json.loads(recon.meta_path.read_text(encoding="utf-8"))
            meta["texture_path"] = str(texture_path.resolve())
            recon.meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    landmarks_meta = dict(recon.landmarks_meta or {})
    if "skin_rgb" not in landmarks_meta:
        try:
            from PIL import Image

            from worker.head_mesh_landmark import _sample_skin_rgb
            from worker.mediapipe_face import detect_face_landmarks

            import numpy as np

            img = np.asarray(Image.open(aligned_front).convert("RGB"))
            h, w = img.shape[:2]
            lm = detect_face_landmarks(img)
            if lm:
                landmarks_meta["skin_rgb"] = _sample_skin_rgb(img, lm, w, h)
        except Exception:
            pass

    job_json = out_dir.parent / "job.json"
    head_dsl: dict[str, Any] = {
        "version": "1.0",
        "pipeline": recon.pipeline,
        "session_id": conversation_id,
        "sources": {"front": str(aligned_front.resolve()), "side": None},
        "mesh_path": str(recon.mesh_obj.resolve()) if recon.mesh_obj else None,
        "texture_path": str(texture_path.resolve()),
        "normal_path": str(normal_path.resolve()) if normal_path and Path(normal_path).exists() else None,
        "emoca_meta_path": str(recon.emoca_meta_path.resolve()) if recon.emoca_meta_path else None,
        "landmarks_meta": landmarks_meta,
        "options": {
            "include_neck": False,
            "include_hair": settings.head_include_hair,
            "use_hair_asset": settings.head_use_hair_asset,  # 使用配置中的设置
            "hair_asset_id": settings.head_hair_asset_id,
            "use_native_uv": recon.pipeline == "photo_head_emoca",
            "front_only_texture": False,
            "add_eyes": recon.pipeline != "photo_head_emoca",
            "target_tris": 28000 if recon.pipeline == "photo_head_emoca" else 22000,
            "face_thickness": 0.006,
            "photo_projection": recon.pipeline != "photo_head_emoca",
            "prune_back_shell": False,
            # Studio portrait: skip rig GLB extras (Jaw/Neck/Root template meshes).
            "use_rig_transfer": False,
            "morphs": ["jaw_open", "blink"],
            "animations": ["Idle", "Nod"],
        },
        "output_dir": str(out_dir),
    }
    job_json.write_text(json.dumps(head_dsl, ensure_ascii=False, indent=2), encoding="utf-8")

    script = ROOT / "worker" / "run_head_pipeline.py"
    log_path = out_dir.parent / "job.log"

    cmd = [
        settings.resolved_blender_bin,
        "-b",
        "-P",
        str(script),
        "--",
        str(job_json),
    ]
    try:
        proc = subprocess.run(
            cmd,
            check=True,
            timeout=max(settings.job_timeout_sec, 300),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(ROOT),
        )
        log_path.write_text((proc.stdout or "") + "\n---\n" + (proc.stderr or ""), encoding="utf-8")
    except Exception as exc:
        log_path.write_text(str(exc), encoding="utf-8")
        studio_db.update_avatar_job(
            job_id,
            status="failed",
            error_code="BLENDER_FAILED",
            finished_at=studio_db.utc_now(),
        )
        studio_db.update_conversation(conversation_id, avatar_status="failed")
        return {
            "job_id": job_id,
            "status": "failed",
            "error_code": "BLENDER_FAILED",
            "conversation_id": conversation_id,
            "error": str(exc)[:500],
        }

    produced = out_dir / "head.glb"
    min_bytes = 200_000 if recon.pipeline == "photo_head_emoca" else 500
    if produced.exists() and produced.stat().st_size > min_bytes:
        head_dest.write_bytes(produced.read_bytes())
        t = out_dir / "thumb.png"
        if t.exists():
            thumb_dest.write_bytes(t.read_bytes())
    else:
        studio_db.update_avatar_job(
            job_id,
            status="failed",
            error_code="NO_OUTPUT",
            finished_at=studio_db.utc_now(),
        )
        studio_db.update_conversation(conversation_id, avatar_status="failed")
        return {"job_id": job_id, "status": "failed", "error_code": "NO_OUTPUT", "conversation_id": conversation_id}

    glb_url = studio_db.head_glb_url(conversation_id)
    thumb_url = f"/files/conversations/{conversation_id}/thumb.png" if thumb_dest.exists() else None
    now = studio_db.utc_now()

    emoca_fallback = False
    pipeline_json = recon_dir / "pipeline.json"
    if pipeline_json.exists():
        try:
            meta = json.loads(pipeline_json.read_text(encoding="utf-8"))
            emoca_fallback = bool(meta.get("fallback"))
        except Exception:
            pass

    studio_db.update_avatar_job(
        job_id,
        status="done",
        pipeline=actual_pipeline,
        head_glb_url=glb_url,
        thumb_url=thumb_url,
        error_code="EMOCA_FALLBACK" if emoca_fallback and prefer in {"auto", "emoca"} else None,
        finished_at=now,
    )
    studio_db.update_conversation(
        conversation_id,
        avatar_glb_url=glb_url,
        avatar_status="ready",
    )

    studio_hub.broadcast_sync(
        "avatar.reload",
        {"conversation_id": conversation_id, "glb_url": glb_url},
    )
    studio_hub.broadcast_sync(
        "conversation.updated",
        {
            "id": conversation_id,
            "title": (studio_db.get_conversation(conversation_id) or {}).get("title", ""),
            "avatar_status": "ready",
        },
    )

    return {
        "job_id": job_id,
        "status": "done",
        "conversation_id": conversation_id,
        "head_glb_url": glb_url,
        "thumb_url": thumb_url,
    }
