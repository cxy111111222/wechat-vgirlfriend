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


def _build_simple_head_mesh(front: Path, output_dir: Path) -> HeadReconstructResult | None:
    """Build a simple head mesh using OpenCV face detection (fallback when mediapipe is unavailable)."""
    try:
        import cv2
        import numpy as np
        from PIL import Image
        
        # Load image
        image = np.array(Image.open(front).convert("RGB"))
        h, w = image.shape[:2]
        
        # Convert to grayscale for face detection
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        
        # Load Haar cascade classifier
        face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
        faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(30, 30))
        
        if len(faces) == 0:
            return None
        
        # Take the largest face
        x, y, face_w, face_h = max(faces, key=lambda rect: rect[2] * rect[3])
        
        # Calculate face center and scale
        cx = x + face_w / 2
        cy = y + face_h / 2
        scale = 0.22 / face_h  # Normalize to standard head size
        
        # Create a simple face mesh with predefined vertices
        # This is a simplified face shape with basic features
        num_verts = 68  # Standard 68-point face landmarks pattern
        
        # Create vertices in 2D and extrude to 3D
        verts = []
        
        # Jawline (points 0-16)
        for i in range(17):
            angle = -np.pi + (i / 16) * 2 * np.pi
            vx = np.cos(angle) * 0.5
            vy = -0.4 - np.sin(angle) * 0.1
            vz = 0
            verts.append([vx, vy, vz])
        
        # Left eyebrow (points 17-21)
        for i in range(5):
            verts.append([-0.35 + i * 0.0875, 0.25 - i * 0.02, 0.02])
        
        # Right eyebrow (points 22-26)
        for i in range(5):
            verts.append([0.0125 + i * 0.0875, 0.25 - i * 0.02, 0.02])
        
        # Nose bridge (points 27-30)
        for i in range(4):
            verts.append([0, 0.15 - i * 0.08, 0.05 + i * 0.02])
        
        # Nose tip (point 30) - already added
        # Nose bottom (points 31-35)
        verts.append([-0.08, -0.05, 0.02])
        verts.append([-0.04, -0.08, 0.01])
        verts.append([0, -0.1, 0])
        verts.append([0.04, -0.08, 0.01])
        verts.append([0.08, -0.05, 0.02])
        
        # Left eye (points 36-41)
        for i in range(6):
            angle = (i / 6) * 2 * np.pi - np.pi/2
            verts.append([-0.18 + np.cos(angle) * 0.07, 0.1 + np.sin(angle) * 0.06, 0.03])
        
        # Right eye (points 42-47)
        for i in range(6):
            angle = (i / 6) * 2 * np.pi - np.pi/2
            verts.append([0.18 + np.cos(angle) * 0.07, 0.1 + np.sin(angle) * 0.06, 0.03])
        
        # Outer mouth (points 48-59)
        for i in range(12):
            angle = -np.pi/2 + (i / 12) * np.pi
            vx = np.cos(angle) * 0.15
            vy = -0.2 + np.sin(angle) * 0.1
            verts.append([vx, vy, 0])
        
        # Inner mouth (points 60-67)
        for i in range(8):
            angle = -np.pi/2 + (i / 8) * np.pi
            vx = np.cos(angle) * 0.08
            vy = -0.18 + np.sin(angle) * 0.05
            verts.append([vx, vy, 0.01])
        
        verts = np.array(verts, dtype=np.float64)
        
        # Scale and position
        verts[:, :2] *= scale
        verts[:, 1] *= -1  # Flip Y
        
        # Create simple triangular faces
        faces = []
        
        # Create face triangles (simplified)
        # Jawline to nose bridge
        for i in range(16):
            faces.append([i, i+1, 27])
        
        # Nose bridge to nose tip
        for i in range(27, 30):
            faces.append([i, i+1, 30])
        
        # Nose tip to nose bottom
        faces.append([30, 31, 32])
        faces.append([30, 32, 33])
        faces.append([30, 33, 34])
        faces.append([30, 34, 35])
        
        # Eyes
        for i in range(36, 41):
            faces.append([i, i+1, 27])
        for i in range(42, 47):
            faces.append([i, i+1, 27])
        
        # Mouth
        for i in range(48, 59):
            faces.append([i, i+1, 60])
        for i in range(60, 67):
            faces.append([i, i+1, 33])
        
        faces = np.array(faces, dtype=np.int32)
        
        # Write OBJ file
        mesh_obj = output_dir / "face_mesh.obj"
        lines = ["# Simple Face Mesh (OpenCV fallback)", "o Face"]
        
        for vx, vy, vz in verts:
            lines.append(f"v {vx:.6f} {vy:.6f} {vz:.6f}")
            # Simple UV mapping
            u = (vx / scale + cx) / w
            v = 1.0 - (vy / -scale + cy) / h
            lines.append(f"vt {max(0.0, min(1.0, u)):.6f} {max(0.0, min(1.0, v)):.6f}")
        
        for a, b, c in faces:
            lines.append(f"f {a+1}/{a+1} {b+1}/{b+1} {c+1}/{c+1}")
        
        mesh_obj.write_text("\n".join(lines) + "\n", encoding="utf-8")
        
        # Save texture
        texture_path = output_dir / "face_texture.jpg"
        Image.fromarray(image).save(texture_path, quality=92)
        
        # Estimate landmarks metadata
        landmarks_meta = {
            "eye_left": [-0.18 * scale, 0.1 * scale, 0.03],
            "eye_right": [0.18 * scale, 0.1 * scale, 0.03],
            "eye_radius": 0.07 * scale,
            "skin_rgb": [0.5, 0.4, 0.35],  # Default skin color
        }
        
        return HeadReconstructResult(
            pipeline="photo_head_bust",
            mesh_obj=mesh_obj,
            texture_path=texture_path,
            landmarks_meta=landmarks_meta,
        )
    
    except Exception as e:
        logger.error(f"Failed to build simple head mesh: {e}")
        return None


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
    from worker.emoca_model import model_has_weights

    return model_has_weights(path)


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
    stages: list[str] = []
    if model:
        from worker.emoca_model import available_stages

        stages = available_stages(model)
    return {
        "python": py,
        "python_ok": bool(py and Path(py).is_file()),
        "model_dir": str(model) if model else None,
        "model_ok": model is not None and bool(stages),
        "weights_ok": bool(stages),
        "available_stages": stages,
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
    
    # 降级方案：使用 OpenCV 人脸检测构建简单头部网格
    simple_bust = _build_simple_head_mesh(aligned_image, out_dir)
    if simple_bust:
        simple_bust.meta_path = _write_pipeline_meta(
            out_dir,
            pipeline=simple_bust.pipeline,
            mesh_path=simple_bust.mesh_obj,
            texture_path=simple_bust.texture_path,
            fallback=True,
            emoca_errors=emoca_errors,
        )
        return simple_bust

    return HeadReconstructResult(
        pipeline="photo_head_bust",
        error_code="MISSING_DEPS",
        detail="mediapipe not installed or no face detected",
    )


def reconstruct_head_from_photo(front: Path, output_dir: Path, prefer: str = "auto") -> HeadReconstructResult:
    """Backward-compatible wrapper."""
    return reconstruct_head(front, output_dir, prefer=prefer)
