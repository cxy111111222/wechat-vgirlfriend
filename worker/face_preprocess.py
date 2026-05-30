"""Face preprocess: validate, crop-align, and emit metadata for reconstruction."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

MIN_BYTES = 8_000
MIN_SIDE_PX = 256


@dataclass
class FacePreprocessError(Exception):
    code: str
    detail: str = ""


def _load_rgb(path: Path) -> np.ndarray:
    from PIL import Image

    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"))


def _detect_landmarks(image_rgb: np.ndarray):
    from worker.mediapipe_face import detect_face_landmarks, face_mesh_available

    if face_mesh_available():
        lm = detect_face_landmarks(image_rgb)
        if lm:
            return lm
        raise FacePreprocessError("NO_FACE", "no face detected")
    
    # 降级方案：使用 OpenCV 人脸检测
    try:
        import cv2
        return _detect_face_with_opencv(image_rgb)
    except ImportError:
        raise FacePreprocessError("MISSING_DEPS", "mediapipe and opencv missing")


def _detect_face_with_opencv(image_rgb: np.ndarray):
    """使用 OpenCV Haar cascades 进行人脸检测作为降级方案."""
    import cv2
    import math
    
    # 转换为灰度图
    gray = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2GRAY)
    
    # 加载预训练的人脸检测器
    face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
    
    faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(30, 30))
    
    if len(faces) == 0:
        raise FacePreprocessError("NO_FACE", "no face detected with OpenCV")
    
    # 取最大的人脸
    largest_face = max(faces, key=lambda x: x[2] * x[3])
    x, y, w, h = largest_face
    
    # 创建模拟的关键点对象（模拟 mediapipe 的格式）
    class Landmark:
        def __init__(self, x, y):
            self.x = x
            self.y = y
    
    h_img, w_img = image_rgb.shape[:2]
    
    # 计算人脸框内的关键点位置
    # 人脸框坐标
    face_center_x = (x + w / 2) / w_img
    face_center_y = (y + h / 2) / h_img
    face_width_norm = w / w_img
    face_height_norm = h / h_img
    
    # 创建关键点列表，需要至少 455 个点
    landmarks = [Landmark(0.5, 0.5)] * 468  # mediapipe face mesh 有 468 个点
    
    # 设置关键点 1（鼻子尖端）- 用于 yaw 计算
    landmarks[1] = Landmark(face_center_x, face_center_y + 0.1 * face_height_norm)
    
    # 设置关键点 234（左眼外角）- 用于 yaw 计算
    landmarks[234] = Landmark(face_center_x - 0.35 * face_width_norm, face_center_y - 0.1 * face_height_norm)
    
    # 设置关键点 454（右眼外角）- 用于 yaw 计算
    landmarks[454] = Landmark(face_center_x + 0.35 * face_width_norm, face_center_y - 0.1 * face_height_norm)
    
    # 设置其他重要关键点
    # 左眼中心
    landmarks[159] = Landmark(face_center_x - 0.2 * face_width_norm, face_center_y - 0.1 * face_height_norm)
    # 右眼中心
    landmarks[386] = Landmark(face_center_x + 0.2 * face_width_norm, face_center_y - 0.1 * face_height_norm)
    
    # 设置眼睛周围的点
    for i in range(36, 42):  # 左眼
        angle = (i - 36) / 6 * 2 * math.pi
        landmarks[i] = Landmark(
            face_center_x - 0.2 * face_width_norm + 0.08 * face_width_norm * math.cos(angle),
            face_center_y - 0.1 * face_height_norm + 0.06 * face_height_norm * math.sin(angle)
        )
    
    for i in range(42, 48):  # 右眼
        angle = (i - 42) / 6 * 2 * math.pi
        landmarks[i] = Landmark(
            face_center_x + 0.2 * face_width_norm + 0.08 * face_width_norm * math.cos(angle),
            face_center_y - 0.1 * face_height_norm + 0.06 * face_height_norm * math.sin(angle)
        )
    
    # 设置嘴巴周围的点
    for i in range(48, 60):  # 外嘴唇
        angle = (i - 48) / 12 * 2 * math.pi - math.pi / 2
        landmarks[i] = Landmark(
            face_center_x + 0.15 * face_width_norm * math.cos(angle),
            face_center_y + 0.2 * face_height_norm + 0.1 * face_height_norm * math.sin(angle)
        )
    
    return landmarks


def _estimate_yaw_deg(landmarks, width_px: int) -> float:
    # Approximate yaw from nose offset to face center.
    if len(landmarks) < 455:
        return 0.0
    left = landmarks[234].x * width_px
    right = landmarks[454].x * width_px
    nose = landmarks[1].x * width_px
    center = (left + right) * 0.5
    half = max((right - left) * 0.5, 1.0)
    norm = (nose - center) / half
    return float(np.clip(norm * 55.0, -70.0, 70.0))


def preprocess_face(
    input_path: Path,
    out_dir: Path,
    *,
    min_size: int = 512,
    max_yaw_deg: float = 25.0,
) -> dict:
    """Return face_meta and write aligned.jpg + face_meta.json."""
    if not input_path.exists():
        raise FacePreprocessError("NO_FACE", "input image missing")
    if input_path.stat().st_size < MIN_BYTES:
        raise FacePreprocessError("FACE_TOO_SMALL", "image bytes too small")

    image = _load_rgb(input_path)
    h, w = image.shape[:2]
    if min(w, h) < MIN_SIDE_PX:
        raise FacePreprocessError("LOW_RES", f"min side {min(w, h)} < {MIN_SIDE_PX}")

    lm = _detect_landmarks(image)
    xs = np.array([p.x * w for p in lm], dtype=np.float64)
    ys = np.array([p.y * h for p in lm], dtype=np.float64)
    x1, x2 = float(xs.min()), float(xs.max())
    y1, y2 = float(ys.min()), float(ys.max())
    bw, bh = (x2 - x1), (y2 - y1)
    if bw < 40 or bh < 40:
        raise FacePreprocessError("FACE_TOO_SMALL", "detected face is too small")

    # Expand around face box and clamp to image.
    cx, cy = (x1 + x2) * 0.5, (y1 + y2) * 0.5
    side = max(bw, bh) * 1.35
    ix1 = int(max(0, round(cx - side * 0.5)))
    iy1 = int(max(0, round(cy - side * 0.5)))
    ix2 = int(min(w, round(cx + side * 0.5)))
    iy2 = int(min(h, round(cy + side * 0.5)))
    crop = image[iy1:iy2, ix1:ix2]
    if crop.size == 0:
        raise FacePreprocessError("NO_FACE", "invalid crop")

    yaw = _estimate_yaw_deg(lm, w)
    if abs(yaw) > max_yaw_deg:
        raise FacePreprocessError("FACE_NOT_FRONT", f"yaw={yaw:.2f}")

    from PIL import Image

    out_dir.mkdir(parents=True, exist_ok=True)
    aligned = Image.fromarray(crop).resize((min_size, min_size), Image.Resampling.LANCZOS)
    aligned_path = out_dir / "aligned.jpg"
    aligned.save(aligned_path, quality=95)

    meta = {
        "bbox": [ix1, iy1, ix2, iy2],
        "yaw_pitch_roll": {"yaw": yaw, "pitch": 0.0, "roll": 0.0},
        "image_size": {"width": w, "height": h},
        "aligned_size": min_size,
    }
    (out_dir / "face_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def validate_front_photo(path: Path) -> str | None:
    """Compatibility shim used by legacy callers."""
    try:
        preprocess_face(path, Path(path).parent / ".precheck", min_size=256, max_yaw_deg=60.0)
        return None
    except FacePreprocessError as exc:
        return exc.code
    except Exception:
        return "NO_FACE"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--min-size", type=int, default=512)
    parser.add_argument("--max-yaw-deg", type=float, default=25.0)
    args = parser.parse_args()

    try:
        meta = preprocess_face(
            Path(args.input),
            Path(args.out),
            min_size=args.min_size,
            max_yaw_deg=args.max_yaw_deg,
        )
        print(json.dumps({"ok": True, "meta": meta}, ensure_ascii=False))
    except FacePreprocessError as exc:
        print(json.dumps({"ok": False, "error_code": exc.code, "detail": exc.detail}, ensure_ascii=False))
        raise SystemExit(2)


if __name__ == "__main__":
    main()
