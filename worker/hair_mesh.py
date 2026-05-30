"""Hair: prefer assets/head/hair/*.glb, else safe built-in cap (no scalp extrude)."""

from __future__ import annotations

from pathlib import Path

from worker.hair_assets import resolve_hair_asset_path


def estimate_hair_rgb(texture_path: Path | None, meta: dict | None = None) -> list[float]:
    if meta and meta.get("hair_rgb"):
        c = meta["hair_rgb"]
        if isinstance(c, (list, tuple)) and len(c) >= 3:
            return _clamp_hair_color([float(c[0]), float(c[1]), float(c[2])])

    if texture_path and texture_path.exists():
        try:
            from PIL import Image
            import numpy as np

            img = np.asarray(Image.open(texture_path).convert("RGB"), dtype=np.float32) / 255.0
            h, w = img.shape[:2]
            band = img[: max(12, int(h * 0.3)), :, :]
            lum = 0.299 * band[..., 0] + 0.587 * band[..., 1] + 0.114 * band[..., 2]
            mask = lum < float(np.percentile(lum, 55))
            if int(mask.sum()) >= 30:
                return _clamp_hair_color(band[mask].mean(axis=0).tolist())
        except Exception:
            pass
    return [0.22, 0.16, 0.12]


def _clamp_hair_color(rgb: list[float]) -> list[float]:
    r, g, b = float(rgb[0]), float(rgb[1]), float(rgb[2])
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    if lum < 0.12:
        s = 0.14 / max(lum, 0.02)
        r, g, b = r * s, g * s, b * s
    return [min(max(r, 0.1), 0.38), min(max(g, 0.07), 0.3), min(max(b, 0.05), 0.22)]


def _head_frame(head, forward, up) -> dict:
    from mathutils import Vector

    coords = [v.co.copy() for v in head.data.vertices]
    fwd = Vector(forward).normalized()
    up_v = Vector(up).normalized()
    right = fwd.cross(up_v).normalized()
    up_v = right.cross(fwd).normalized()

    center = sum((Vector(v) for v in coords), Vector()) / len(coords)
    centers = [center + fwd * ((v - center).dot(fwd)) for v in coords]
    heights = [(v - center).dot(up_v) for v in centers]
    fronts = [(v - center).dot(fwd) for v in centers]
    sides = [(v - center).dot(right) for v in centers]

    frame = {
        "center": center,
        "forward": fwd,
        "up": up_v,
        "right": right,
        "max_up": max(heights),
        "min_front": min(fronts),
        "max_front": max(fronts),
        "head_w": max(sides) - min(sides),
        "head_h": max(heights) - min(heights),
    }

    print(f"[Hair] Head frame: center={center}, head_w={frame['head_w']:.3f}, head_h={frame['head_h']:.3f}, max_up={frame['max_up']:.3f}")

    return frame


def build_procedural_hair(
    head,
    texture_path: Path | None,
    landmarks_meta: dict | None,
    options: dict | None,
    *,
    forward: tuple[float, float, float] = (0.0, -1.0, 0.0),
    up: tuple[float, float, float] = (0.0, 0.0, 1.0),
):
    options = options or {}
    include_hair = options.get("include_hair", True)

    print(f"[Hair] build_procedural_hair called, include_hair={include_hair}")

    if include_hair is False:
        print("[Hair] include_hair is False, skipping")
        return None

    print("[Hair] Hair generation disabled")
    return None