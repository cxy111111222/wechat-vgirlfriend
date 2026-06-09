"""Photo albedo cleanup + tangent-space normal map for skin shading."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass
class TextureEnhanceResult:
    albedo_path: Path
    normal_path: Path


def _load_rgb(path: Path) -> np.ndarray:
    from PIL import Image, ImageFilter

    with Image.open(path) as im:
        rgb = np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0
    pil = Image.fromarray((rgb * 255).astype(np.uint8))
    pil = pil.filter(ImageFilter.GaussianBlur(radius=0.6))
    return np.asarray(pil, dtype=np.float32) / 255.0


def _luminance(rgb: np.ndarray) -> np.ndarray:
    return 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]


def _sobel_normal(gray: np.ndarray, strength: float = 2.4) -> np.ndarray:
    """RGB normal map (OpenGL tangent space approximation from photo luminance)."""
    from scipy.ndimage import gaussian_filter, sobel

    g = gaussian_filter(gray.astype(np.float64), sigma=1.2)
    dx = sobel(g, axis=1)
    dy = sobel(g, axis=0)
    dz = np.ones_like(dx) / max(strength, 0.1)
    n = np.stack([-dx, -dy, dz], axis=-1)
    norm = np.linalg.norm(n, axis=-1, keepdims=True)
    n = n / np.maximum(norm, 1e-8)
    return ((n * 0.5 + 0.5) * 255).astype(np.uint8)


def enhance_face_textures(front: Path, output_dir: Path) -> TextureEnhanceResult:
    from PIL import Image

    output_dir.mkdir(parents=True, exist_ok=True)
    rgb = _load_rgb(front)

    albedo = np.clip(rgb * 1.04 + 0.015, 0, 1)
    albedo_path = output_dir / "face_texture.jpg"
    Image.fromarray((albedo * 255).astype(np.uint8)).save(albedo_path, quality=93)

    normal_rgb = _sobel_normal(_luminance(rgb))
    normal_path = output_dir / "face_normal.png"
    Image.fromarray(normal_rgb).save(normal_path)

    return TextureEnhanceResult(albedo_path=albedo_path, normal_path=normal_path)


def enhance_texture(
    aligned_jpg: Path,
    mesh_obj: Path,
    out_dir: Path,
    *,
    size: int = 1024,
    photo_projection: bool = True,
) -> Path:
    """Checklist-compatible wrapper; returns face texture path."""
    _ = mesh_obj, size, photo_projection
    res = enhance_face_textures(aligned_jpg, out_dir)
    return res.albedo_path
