"""EMOCA inference CLI executed inside EMOCA_PYTHON environment."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import traceback
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _patch_numpy_for_chumpy() -> None:
    """NumPy 2.x removed aliases that legacy chumpy/FLAME still import."""
    try:
        import numpy as np
    except ImportError:
        return
    aliases = {
        "bool": np.bool_,
        "int": np.int_,
        "float": np.float_,
        "complex": np.complex_,
        "object": np.object_,
        "unicode": np.str_,
        "str": np.str_,
    }
    for name, val in aliases.items():
        if not hasattr(np, name):
            setattr(np, name, val)


_patch_numpy_for_chumpy()


def _patch_fan_face_alignment() -> None:
    """FAN defaults to CUDA; support CPU and older face-alignment builds."""
    import inspect

    try:
        import face_alignment as fa
        import torch
    except ImportError:
        return

    from gdl.utils import FaceDetector

    def _fan_init(self, device: str | None = None, threshold: float = 0.5) -> None:
        if device is None:
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.face_detector = "sfd"
        self.flip_input = False
        kwargs: dict = {
            "device": str(device),
            "flip_input": self.flip_input,
            "face_detector": self.face_detector,
        }
        if "face_detector_kwargs" in inspect.signature(fa.FaceAlignment.__init__).parameters:
            kwargs["face_detector_kwargs"] = {"filter_threshold": threshold}
        self.model = fa.FaceAlignment(fa.LandmarksType._2D, **kwargs)

    FaceDetector.FAN.__init__ = _fan_init  # type: ignore[method-assign]


def _fail(msg: str, out_dir: Path, code: int = 1) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {"ok": False, "error": msg}
    (out_dir / "emoca_manifest.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False))
    raise SystemExit(code)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--emoca-dir", required=True)
    parser.add_argument("--stage", default=os.environ.get("EMOCA_MODEL_STAGE", "auto"))
    args = parser.parse_args()

    front = Path(args.input)
    out_dir = Path(args.out_dir)
    emoca_dir = Path(args.emoca_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if not front.exists():
        _fail("input image missing", out_dir)
    if not emoca_dir.exists():
        _fail("EMOCA_DIR missing", out_dir)

    from worker.emoca_assets import flame_ready, install_hint, missing_asset_paths, resolve_assets_dir

    assets_dir = resolve_assets_dir()
    if not flame_ready(assets_dir):
        missing = ", ".join(missing_asset_paths(assets_dir)[:5])
        _fail(f"EMOCA_FLAME_MISSING: {install_hint()} Missing: {missing}", out_dir)

    repo_root = Path(__file__).resolve().parents[1]
    third_party_emoca = repo_root / "third_party" / "emoca"
    if third_party_emoca.exists():
        sys.path.insert(0, str(third_party_emoca))

    _patch_fan_face_alignment()

    try:
        import types

        import mediapipe as _mp

        if "mediapipe.python" not in sys.modules:
            mp_python = types.ModuleType("mediapipe.python")
            mp_python.solutions = _mp.solutions
            sys.modules["mediapipe.python"] = mp_python
            sys.modules["mediapipe.python.solutions"] = _mp.solutions
    except Exception:
        pass

    try:
        from gdl_apps.EMOCA.utils.load import load_model
        from gdl_apps.EMOCA.utils.io import save_obj
        from gdl.datasets.ImageTestDataset import TestData
    except ImportError as exc:
        _fail(f"EMOCA import failed: {exc}", out_dir)

    try:
        import torch

        device = "cuda" if torch.cuda.is_available() else "cpu"
        if device == "cpu":
            torch.set_num_threads(max(1, min(8, os.cpu_count() or 4)))
    except Exception:
        device = "cpu"

    def resolve_model(base: Path) -> tuple[Path, str]:
        if (base / "cfg.yaml").is_file():
            return base.parent, base.name
        for name in ("EMOCA_v2_lr_mse_20", "EMOCA_v2_lr_mse_15", "EMOCA_v2_mp", "EMOCA_v2"):
            c = base / name
            if (c / "cfg.yaml").is_file():
                return base, name
        raise FileNotFoundError(f"invalid EMOCA model folder: {base}")

    try:
        model_root, model_name = resolve_model(emoca_dir)
    except Exception as exc:
        _fail(str(exc), out_dir)

    model_dir = model_root / model_name
    from worker.emoca_model import available_stages, model_has_weights, resolve_emoca_stage

    if not model_has_weights(model_dir):
        stages = available_stages(model_dir)
        _fail(
            f"EMOCA weights missing: no .ckpt under detail/coarse checkpoints (found stages: {stages})",
            out_dir,
        )

    stage = resolve_emoca_stage(model_dir, args.stage, device)

    try:
        emoca, _conf = load_model(
            str(model_root),
            model_name,
            stage,
            allow_stage_revert=True,
        )
        if emoca is None:
            _fail(f"EMOCA load_model returned None (stage={stage})", out_dir)
        if device == "cuda":
            emoca = emoca.cuda()
        emoca.eval()
    except Exception as exc:
        tb = traceback.format_exc(limit=2)
        _fail(f"EMOCA load_model failed: {exc}\n{tb}", out_dir)

    try:
        dataset = TestData(str(front), face_detector="fan", max_detection=1)
        batch = dataset[0]
        image = batch["image"]
        if image.ndim == 3:
            image = image.unsqueeze(0)
        image = image.to(device)
        with torch.no_grad():
            vals = emoca.encode({"image": image}, training=False)
            vals = emoca.decode(vals, training=False)
    except Exception as exc:
        tb = traceback.format_exc(limit=2)
        _fail(f"EMOCA inference failed: {exc}\n{tb}", out_dir)

    mesh = out_dir / "mesh.obj"
    try:
        save_obj(emoca, str(mesh), vals, i=0)
    except Exception as exc:
        tb = traceback.format_exc(limit=2)
        _fail(f"EMOCA save mesh failed: {exc}\n{tb}", out_dir)
    if not mesh.exists():
        _fail("EMOCA produced no mesh", out_dir)

    raw_head = out_dir / "raw_head.obj"
    if mesh.resolve() != raw_head.resolve():
        shutil.copy2(mesh, raw_head)

    albedo = None
    for pattern in ("*albedo*.png", "*albedo*.jpg", "*.png", "*.jpg"):
        for p in sorted(out_dir.rglob(pattern)):
            if p.name.lower().startswith("thumb"):
                continue
            if p.suffix.lower() in {".png", ".jpg", ".jpeg"} and p.stat().st_size > 2000:
                albedo = out_dir / "albedo.png"
                shutil.copy2(p, albedo)
                break
        if albedo:
            break

    emoca_meta = {
        "coordinate_system": "Y_UP_Z_FORWARD",
        "note": "normalize in run_head_pipeline.py",
        "stage": stage,
        "device": device,
    }
    (out_dir / "emoca_meta.json").write_text(json.dumps(emoca_meta, ensure_ascii=False, indent=2), encoding="utf-8")

    manifest = {
        "ok": True,
        "mesh": str(raw_head),
        "texture": str(albedo) if albedo else None,
        "meta": str(out_dir / "emoca_meta.json"),
        "device": device,
        "stage": stage,
        "model": str(emoca_dir),
    }
    (out_dir / "emoca_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False))


if __name__ == "__main__":
    main()
