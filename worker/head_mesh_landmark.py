"""MediaPipe face mesh — front face with real topology and photo UV (no shell extrusion)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

# MediaPipe indices: nose / mouth / eye regions get extra depth.
_NOSE = {1, 2, 4, 5, 6, 19, 94, 168, 195, 197, 326, 327}
_MOUTH = {0, 13, 14, 17, 37, 39, 40, 61, 78, 80, 81, 82, 91, 146, 185, 191, 267, 269, 270, 291, 308, 311, 312, 314, 317, 318, 321, 324, 375, 402, 405, 409, 415}
_EYES = {33, 133, 159, 145, 153, 263, 362, 374, 386, 387}
_LEFT_EYE = (33, 133, 159, 145, 153)
_RIGHT_EYE = (263, 362, 386, 374)


@dataclass
class LandmarkMeshResult:
    mesh_obj: Path
    texture_path: Path
    landmark_count: int
    triangle_count: int
    landmarks_meta: dict | None = None


def landmark_mesh_available() -> bool:
    from worker.mediapipe_face import face_mesh_available

    return face_mesh_available()


def _load_image(path: Path) -> np.ndarray:
    from PIL import Image

    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"))


def _get_facemesh_triangles(max_index: int) -> np.ndarray:
    from mediapipe.tasks.python.vision.face_landmarker import FaceLandmarksConnections

    tess = FaceLandmarksConnections.FACE_LANDMARKS_TESSELATION
    triangles: list[tuple[int, int, int]] = []
    for i in range(0, len(tess), 3):
        e0, e1, e2 = tess[i], tess[i + 1], tess[i + 2]
        verts = {e0.start, e0.end, e1.start, e1.end, e2.start, e2.end}
        if len(verts) != 3 or max(verts) >= max_index:
            continue
        triangles.append((e0.start, e0.end, next(v for v in verts if v not in (e0.start, e0.end))))
    return np.asarray(triangles, dtype=np.int32)


def _eye_center(pts: np.ndarray, indices: tuple[int, ...]) -> np.ndarray:
    sel = pts[list(indices)]
    return sel.mean(axis=0)


def _eye_radius(pts: np.ndarray, indices: tuple[int, ...]) -> float:
    sel = pts[list(indices)]
    span = np.linalg.norm(sel.max(axis=0) - sel.min(axis=0))
    return max(span * 0.18, 0.008)


def _sample_skin_rgb(image: np.ndarray, lm, w: int, h: int) -> list[float]:
    """Average cheek color for back-of-head shell."""
    cheek_idx = (234, 454, 93, 323)
    colors = []
    for i in cheek_idx:
        if i >= len(lm):
            continue
        x = int(max(0, min(w - 1, lm[i].x * w)))
        y = int(max(0, min(h - 1, lm[i].y * h)))
        colors.append(image[y, x])
    if not colors:
        return [0.82, 0.68, 0.58]
    mean = np.mean(colors, axis=0) / 255.0
    return [float(mean[0]), float(mean[1]), float(mean[2])]


def _seal_eye_sockets(pts: np.ndarray) -> None:
    """Pull eyelid ring inward so eye spheres sit under lids, not on forehead."""
    for indices in (_LEFT_EYE, _RIGHT_EYE):
        center = _eye_center(pts, indices)
        for i in indices:
            d = np.linalg.norm(pts[i, :2] - center[:2])
            if d < _eye_radius(pts, indices) * 1.35:
                pts[i, 2] -= 0.003


def _enhance_depth(pts: np.ndarray) -> None:
    center_xy = pts[:, :2].mean(axis=0)
    radial = np.linalg.norm(pts[:, :2] - center_xy, axis=1)
    radial_norm = radial / (radial.max() + 1e-8)

    pts[:, 2] *= 2.15
    z_span = pts[:, 2].max() - pts[:, 2].min()
    if z_span > 1e-6:
        pts[:, 2] -= radial_norm * z_span * 0.04

    for i in range(len(pts)):
        if i in _NOSE:
            pts[i, 2] += z_span * 0.06
        elif i in _MOUTH:
            pts[i, 2] += z_span * 0.02
        elif i in _EYES:
            pts[i, 2] -= z_span * 0.015


def _write_obj(
    path: Path,
    verts: np.ndarray,
    faces: np.ndarray,
    img_w: int,
    img_h: int,
    cx: float,
    cy: float,
    scale: float,
) -> None:
    inv = 1.0 / scale if scale else 1.0
    lines: list[str] = ["# Avatar Studio face", "o Face"]
    for x, y, z in verts:
        lines.append(f"v {x:.6f} {y:.6f} {z:.6f}")
        u = (x * inv + cx) / img_w
        v = 1.0 - (y * -inv + cy) / img_h
        lines.append(f"vt {max(0.0, min(1.0, u)):.6f} {max(0.0, min(1.0, v)):.6f}")
    for a, b, c in faces:
        i, j, k = a + 1, b + 1, c + 1
        lines.append(f"f {i}/{i} {j}/{j} {k}/{k}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_landmark_mesh(front: Path, output_dir: Path) -> LandmarkMeshResult | None:
    from worker.mediapipe_face import detect_face_landmarks

    if not landmark_mesh_available():
        return None

    output_dir.mkdir(parents=True, exist_ok=True)
    image = _load_image(front)
    h, w = image.shape[:2]

    lm = detect_face_landmarks(image)
    if not lm:
        return None

    n = len(lm)
    pts = np.array([[p.x * w, p.y * h, p.z * w] for p in lm], dtype=np.float64)
    cx, cy, cz = pts[:, 0].mean(), pts[:, 1].mean(), pts[:, 2].mean()
    pts[:, 0] -= cx
    pts[:, 1] -= cy
    pts[:, 2] -= cz

    height = pts[:, 1].max() - pts[:, 1].min()
    if height < 1e-3:
        return None
    scale = 0.22 / height
    pts[:, :2] *= scale
    pts[:, 2] *= scale
    _enhance_depth(pts)
    pts[:, 1] *= -1
    _seal_eye_sockets(pts)

    triangles = _get_facemesh_triangles(n)
    if len(triangles) == 0:
        return None

    eye_l = pts[159].copy() if len(pts) > 159 else _eye_center(pts, _LEFT_EYE)
    eye_r = pts[386].copy() if len(pts) > 386 else _eye_center(pts, _RIGHT_EYE)
    front_z = float(np.percentile(pts[:, 2], 94))
    eye_l[2] = front_z - 0.005
    eye_r[2] = front_z - 0.005
    r_l = _eye_radius(pts, _LEFT_EYE)
    r_r = _eye_radius(pts, _RIGHT_EYE)
    landmarks_meta = {
        "eye_left": [float(eye_l[0]), float(eye_l[1]), float(eye_l[2])],
        "eye_right": [float(eye_r[0]), float(eye_r[1]), float(eye_r[2])],
        "eye_radius": float(max(r_l, r_r)),
        "skin_rgb": _sample_skin_rgb(image, lm, w, h),
    }

    from PIL import Image

    texture_path = output_dir / "face_texture.jpg"
    Image.fromarray(image).save(texture_path, quality=92)

    mesh_obj = output_dir / "face_mesh.obj"
    _write_obj(mesh_obj, pts, triangles, w, h, cx, cy, scale)

    return LandmarkMeshResult(
        mesh_obj=mesh_obj,
        texture_path=texture_path,
        landmark_count=n,
        triangle_count=len(triangles),
        landmarks_meta=landmarks_meta,
    )


def build_landmark_bust_mesh(aligned_jpg: Path, out_dir: Path) -> Path:
    """Checklist-compatible fallback API; returns face_mesh.obj path."""
    result = build_landmark_mesh(aligned_jpg, out_dir)
    if not result:
        raise RuntimeError("NO_FACE")
    return result.mesh_obj
