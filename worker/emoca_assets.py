"""EMOCA runtime asset paths and readiness checks."""

from __future__ import annotations

import os
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ASSETS_DIR = ROOT / "third_party" / "emoca" / "assets"

# Minimum set required for EMOCA v2 inference (texture/BFM optional for our pipeline).
REQUIRED_REL_PATHS = (
    "FLAME/geometry/generic_model.pkl",
    "FLAME/geometry/head_template.obj",
    "FLAME/geometry/landmark_embedding.npy",
    "FLAME/geometry/mediapipe_landmark_embedding.npz",
    "FLAME/mask/uv_face_mask.png",
    "FLAME/mask/uv_face_eye_mask.png",
    "DECA/data/deca_model.tar",
    "FaceRecognition/resnet50_ft_weight.pkl",
)

DOWNLOAD_URLS = {
    "FLAME.zip": "https://download.is.tue.mpg.de/emoca/assets/FLAME.zip",
    "DECA.zip": "https://download.is.tue.mpg.de/emoca/assets/DECA.zip",
    "FaceRecognition.zip": "https://download.is.tue.mpg.de/emoca/assets/FaceRecognition.zip",
}


def resolve_assets_dir() -> Path:
    env = os.environ.get("EMOCA_ASSETS_DIR", "").strip()
    if not env:
        try:
            from api.config import settings

            env = (getattr(settings, "emoca_assets_dir", None) or "").strip()
        except Exception:
            env = ""
    if env:
        return Path(env)
    return DEFAULT_ASSETS_DIR


def missing_asset_paths(assets_dir: Path | None = None) -> list[str]:
    base = assets_dir or resolve_assets_dir()
    missing: list[str] = []
    for rel in REQUIRED_REL_PATHS:
        if not (base / rel).is_file():
            missing.append(rel)
    return missing


def flame_ready(assets_dir: Path | None = None) -> bool:
    return len(missing_asset_paths(assets_dir)) == 0


def install_hint() -> str:
    return (
        "EMOCA FLAME/DECA assets missing. Run: .\\scripts\\download_emoca_assets.ps1 "
        "(or set EMOCA_ASSETS_DIR to a folder containing FLAME/, DECA/, FaceRecognition/)."
    )


def extract_zip(zip_path: Path, dest_dir: Path) -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(dest_dir)
