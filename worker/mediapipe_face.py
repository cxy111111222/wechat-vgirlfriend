"""MediaPipe FaceMesh helper (supports mp.solutions and 0.10.x direct import)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np


def face_mesh_available() -> bool:
    return _load_face_mesh_module() is not None


def _load_face_mesh_module() -> Any | None:
    try:
        import mediapipe as mp

        if hasattr(mp, "solutions"):
            return mp.solutions.face_mesh
    except ImportError:
        pass
    try:
        from mediapipe.python.solutions import face_mesh

        return face_mesh
    except ImportError:
        return None


def detect_face_landmarks(image_rgb: np.ndarray) -> list[Any] | None:
    """Return landmark list for the first face, or None if no face / no mediapipe."""
    mod = _load_face_mesh_module()
    if mod is None:
        return None
    with mod.FaceMesh(
        static_image_mode=True,
        max_num_faces=1,
        refine_landmarks=True,
        min_detection_confidence=0.45,
    ) as face_mesh:
        result = face_mesh.process(image_rgb)
        if not result.multi_face_landmarks:
            return None
        return list(result.multi_face_landmarks[0].landmark)


def detect_face_in_image(path: Path) -> bool | None:
    """True/False when mediapipe is installed; None when mediapipe is missing."""
    if not face_mesh_available():
        return None
    try:
        from PIL import Image
    except ImportError:
        return None
    lm = detect_face_landmarks(np.asarray(Image.open(path).convert("RGB")))
    return lm is not None
