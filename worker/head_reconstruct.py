"""Head reconstruction router: EMOCA preferred, landmark bust fallback."""

from __future__ import annotations

import json
import logging
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class HeadReconstructResult:
    pipeline: str
    mesh_obj: Path | None = None
    texture_path: Path | None = None
    normal_path: Path | None = None
    meta_path: Path | None = None
    emoca_meta_path: Path | None = None
    landmarks_meta: dict | None = None
    error_code: str | None = None
    detail: str | None = None


def _model_search_paths() -> list[Path]:
    root = Path(__file__).resolve().parents[1]
    env_dir = os.environ.get("EMOCA_DIR", "").strip()
    if not env_dir:
        try:
            from api.config import settings

            env_dir = (settings.emoca_dir or "").strip()
        except Exception:
            pass
    paths = []
    if env_dir:
        env_path = Path(env_dir)
        paths.append(env_path)
        paths.append(env_path / "models")
        paths.append(env_path / "EMOCA" / "models")
        paths.append(env_path / "EMOCA")
        paths.append(env_path / "EMOCA_v2")
        paths.append(env_path / "EMOCA_v2_lr_mse_15")
        paths.append(env_path / "EMOCA_v2_lr_mse_20")
        paths.append(env_path / "EMOCA_v2_mp")
    paths.extend(
        [
            root / "models" / "EMOCA" / "EMOCA_v2_lr_mse_20",
            root / "models" / "EMOCA" / "EMOCA_v2_lr_mse_15",
            root / "models" / "EMOCA" / "EMOCA_v2_mp",
            root / "models" / "EMOCA" / "EMOCA_v2",
            root / "models" / "EMOCA_v2_lr_mse_20",
            root / "models" / "EMOCA_v2_lr_mse_15",
            root / "models" / "EMOCA_v2_mp",
            root / "models" / "EMOCA_v2",
            root / "third_party" / "emoca" / "assets" / "EMOCA" / "models" / "EMOCA_v2_lr_mse_20",
            root / "third_party" / "emoca" / "assets" / "EMOCA" / "models" / "EMOCA_v2_mp",
            root / "third_party" / "emoca" / "assets" / "EMOCA" / "models" / "EMOCA_v2",
        ]
    )
    uniq: list[Path] = []
    seen: set[str] = set()
    for p in paths:
        key = str(p.resolve()) if p.exists() else str(p)
        if key in seen:
            continue
        seen.add(key)
        uniq.append(p)
    return uniq


def _is_emoca_model_dir(path: Path) -> bool:
    if not path.exists() or not path.is_dir():
        return False
    if not (path / "cfg.yaml").is_file():
        return False
    detail = path / "detail" / "checkpoints"
    coarse = path / "coarse" / "checkpoints"
    # Accept detail-only package for degraded compatibility, but prefer both.
    return detail.exists() or coarse.exists()


def _pick_emoca_model_dir() -> Path | None:
    for p in _model_search_paths():
        if _is_emoca_model_dir(p):
            return p
        if p.is_dir():
            for name in ("EMOCA_v2_lr_mse_20", "EMOCA_v2_lr_mse_15", "EMOCA_v2_mp", "EMOCA_v2"):
                candidate = p / name
                if _is_emoca_model_dir(candidate):
                    return candidate
    return None


def _emoca_python() -> str:
    py = os.environ.get("EMOCA_PYTHON", "").strip()
    if py:
        return py
    try:
        from api.config import settings

        return (settings.emoca_python or "").strip()
    except Exception:
        return ""


def emoca_ready() -> bool:
    emoca_py = _emoca_python()
    if not emoca_py or not Path(emoca_py).is_file():
        return False
    if _pick_emoca_model_dir() is None:
        return False
    try:
        from worker.emoca_assets import flame_ready

        return flame_ready()
    except Exception:
        return False


def emoca_status() -> dict[str, object]:
    """Diagnostics for /health and error messages."""
    py = _emoca_python()
    model = _pick_emoca_model_dir()
    missing: list[str] = []
    try:
        from worker.emoca_assets import flame_ready, missing_asset_paths, resolve_assets_dir

        assets = resolve_assets_dir()
        missing = missing_asset_paths(assets)
        assets_ok = flame_ready(assets)
    except Exception as exc:
        assets_ok = False
        missing = [str(exc)]
    return {
        "python": py,
        "python_ok": bool(py and Path(py).is_file()),
        "model_dir": str(model) if model else None,
        "model_ok": model is not None,
        "assets_ok": assets_ok,
        "missing_assets": missing,
    }


def _emoca_timeout_sec() -> int:
    try:
        from api.config import settings

        return max(120, int(settings.emoca_timeout_sec))
    except Exception:
        return 600


def _read_emoca_error(output_dir: Path) -> str:
    manifest_path = output_dir / "emoca_manifest.json"
    if not manifest_path.exists():
        return "emoca unavailable or failed"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("ok"):
            return ""
        err = str(manifest.get("error") or "emoca failed")
        if "EMOCA_FLAME_MISSING" in err:
            return "EMOCA_FLAME_MISSING"
        if "timeout" in err.lower():
            return "EMOCA_TIMEOUT"
        return err[:240]
    except json.JSONDecodeError:
        return "emoca manifest invalid"


def _try_emoca(front: Path, output_dir: Path) -> tuple[HeadReconstructResult | None, str]:
    emoca_py = _emoca_python()
    if not emoca_py or not Path(emoca_py).is_file():
        return None, "EMOCA_PYTHON_MISSING"

    try:
        from worker.emoca_assets import flame_ready, install_hint

        if not flame_ready():
            return None, f"EMOCA_FLAME_MISSING: {install_hint()}"
    except Exception as exc:
        return None, f"EMOCA_ASSETS_CHECK_FAILED: {exc}"

    script = Path(__file__).resolve().parent / "run_emoca_subprocess.py"
    if not script.exists():
        return None, "EMOCA_SCRIPT_MISSING"

    output_dir.mkdir(parents=True, exist_ok=True)
    model_dir = _pick_emoca_model_dir()
    if model_dir is None:
        return None, "EMOCA_MODEL_MISSING"

    timeout_sec = _emoca_timeout_sec()
    try:
        proc = subprocess.run(
            [emoca_py, str(script), str(front), str(output_dir), str(model_dir)],
            check=False,
            timeout=timeout_sec,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(Path(__file__).resolve().parents[1]),
        )
    except subprocess.TimeoutExpired:
        logger.warning("EMOCA subprocess timeout after %ss", timeout_sec)
        return None, "EMOCA_TIMEOUT"
    except Exception as exc:
        logger.warning("EMOCA subprocess failed: %s", exc)
        return None, "EMOCA_SUBPROCESS_FAILED"

    err_msg = _read_emoca_error(output_dir)
    if err_msg:
        logger.warning("EMOCA: %s", err_msg)
        return None, err_msg

    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "")[-400:]
        logger.warning("EMOCA exit %s: %s", proc.returncode, tail)
        return None, "EMOCA_SUBPROCESS_FAILED"

    mesh = None
    for name in ("emoca_head.glb", "emoca_head.obj"):
        p = output_dir / name
        if p.exists():
            mesh = p
            break

    if not mesh:
        return None, "EMOCA_MESH_MISSING"

    tex = output_dir / "face_texture.jpg"
    if not tex.exists():
        tex = None
    normal = output_dir / "face_normal.png"
    if not normal.exists():
        normal = None
    return (
        HeadReconstructResult(
            pipeline="photo_head_emoca",
            mesh_obj=mesh,
            texture_path=tex,
            normal_path=normal,
            emoca_meta_path=(output_dir / "emoca_meta.json") if (output_dir / "emoca_meta.json").exists() else None,
        ),
        "",
    )


def _build_bust_mesh(front: Path, output_dir: Path) -> HeadReconstructResult | None:
    from worker.head_mesh_landmark import build_landmark_mesh, landmark_mesh_available

    if not landmark_mesh_available():
        return None

    lm = build_landmark_mesh(front, output_dir)
    if not lm:
        return None

    return HeadReconstructResult(
        pipeline="photo_head_bust",
        mesh_obj=lm.mesh_obj,
        landmarks_meta=lm.landmarks_meta,
    )


def _write_pipeline_meta(
    out_dir: Path,
    *,
    pipeline: str,
    mesh_path: Path | None,
    texture_path: Path | None,
    fallback: bool,
    emoca_errors: list[str] | None = None,
) -> Path:
    emoca_version = "v2" if pipeline == "photo_head_emoca" else None
    payload = {
        "pipeline": pipeline,
        "mesh_path": str(mesh_path) if mesh_path else None,
        "texture_path": str(texture_path) if texture_path else None,
        "fallback": fallback,
        "emoca_version": emoca_version,
        "emoca_errors": emoca_errors or [],
    }
    path = out_dir / "pipeline.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def reconstruct_head(
    aligned_image: Path,
    out_dir: Path,
    *,
    prefer: str = "auto",
    side_image: Path | None = None,
) -> HeadReconstructResult:
    del side_image
    out_dir.mkdir(parents=True, exist_ok=True)

    prefer_norm = (prefer or "auto").strip().lower()
    try_emoca = prefer_norm in {"auto", "emoca"}
    emoca_errors: list[str] = []
    if try_emoca:
        emoca, emoca_err = _try_emoca(aligned_image, out_dir)
        if emoca:
            emoca.meta_path = _write_pipeline_meta(
                out_dir,
                pipeline=emoca.pipeline,
                mesh_path=emoca.mesh_obj,
                texture_path=emoca.texture_path,
                fallback=False,
            )
            return emoca
        emoca_errors.append(emoca_err or "emoca unavailable or failed")
        if prefer_norm == "emoca":
            code = "EMOCA_UNAVAILABLE"
            if emoca_err and emoca_err.startswith("EMOCA_"):
                code = emoca_err.split(":", 1)[0].strip()
            return HeadReconstructResult(
                pipeline="photo_head_emoca",
                error_code=code,
                detail=emoca_err or "emoca requested but unavailable or failed",
            )

    bust = _build_bust_mesh(aligned_image, out_dir)
    if bust:
        bust.meta_path = _write_pipeline_meta(
            out_dir,
            pipeline=bust.pipeline,
            mesh_path=bust.mesh_obj,
            texture_path=bust.texture_path,
            fallback=True,
            emoca_errors=emoca_errors,
        )
        return bust

    return HeadReconstructResult(
        pipeline="photo_head_bust",
        error_code="MISSING_DEPS",
        detail="mediapipe not installed or no face detected",
    )


def reconstruct_head_from_photo(front: Path, output_dir: Path, prefer: str = "auto") -> HeadReconstructResult:
    """Backward-compatible wrapper."""
    return reconstruct_head(front, output_dir, prefer=prefer)
