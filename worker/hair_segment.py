"""Hair segmentation: extract hair mask and color from user photo."""

from __future__ import annotations

from pathlib import Path

import numpy as np


def extract_hair_mask_and_color(
    aligned_image_path: Path,
    face_meta_path: Path | None = None,
) -> dict:
    """Extract hair region mask and dominant color from aligned face image.

    Returns:
        dict with keys:
            - hair_mask_path: Path to saved hair mask PNG (grayscale)
            - hair_rgb: [r, g, b] normalized 0-1 hair color
            - hair_region: dict with bounding box info
            - confidence: float 0-1 confidence score
    """
    from PIL import Image
    import cv2

    img = Image.open(aligned_image_path).convert("RGB")
    img_arr = np.array(img)
    h, w = img_arr.shape[:2]

    face_meta = {}
    if face_meta_path and face_meta_path.exists():
        import json
        face_meta = json.loads(face_meta_path.read_text(encoding="utf-8"))

    hair_mask = _compute_hair_mask(img_arr, face_meta)
    hair_rgb = _extract_hair_color(img_arr, hair_mask)
    confidence = _compute_confidence(hair_mask, img_arr)

    out_dir = aligned_image_path.parent
    hair_mask_pil = Image.fromarray(hair_mask.astype(np.uint8), mode="L")
    hair_mask_path = out_dir / "hair_mask.png"
    hair_mask_pil.save(hair_mask_path, optimize=True)

    result = {
        "hair_mask_path": str(hair_mask_path),
        "hair_rgb": hair_rgb,
        "confidence": confidence,
        "hair_region": {
            "top_y": int(np.where(hair_mask > 127)[0].min()) if hair_mask.any() else 0,
            "bottom_y": int(np.where(hair_mask > 127)[0].max()) if hair_mask.any() else h // 2,
            "left_x": int(np.where(hair_mask > 127)[1].min()) if hair_mask.any() else 0,
            "right_x": int(np.where(hair_mask > 127)[1].max()) if hair_mask.any() else w,
        },
    }

    print(f"[HairSeg] hair_rgb={hair_rgb}, confidence={confidence:.2f}")
    return result


def _compute_hair_mask(img_rgb: np.ndarray, face_meta: dict) -> np.ndarray:
    """Compute hair region mask using color and spatial cues.

    Strategy:
    1. Upper half of image (above face) is candidate hair region
    2. Dark pixels in upper region are likely hair
    3. Use skin color rejection for better accuracy
    """
    import cv2

    h, w = img_rgb.shape[:2]
    gray = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2GRAY)

    lab = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2LAB)
    l_channel = lab[:, :, 0]

    face_top = h // 2
    if face_meta and "face_bbox" in face_meta:
        bbox = face_meta["face_bbox"]
        face_top = int(bbox.get("y1", h // 2))

    upper_region = np.zeros((h, w), dtype=np.float32)
    upper_region[:face_top, :] = 1.0

    low_l_mask = (l_channel < 45).astype(np.float32)

    dark_mask = (gray < 55).astype(np.float32)

    not_skin = _create_not_skin_mask(img_rgb)

    hair_candidate = low_l_mask * dark_mask * not_skin * upper_region

    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    hair_candidate = cv2.morphologyEx(hair_candidate, cv2.MORPH_CLOSE, kernel, iterations=2)
    hair_candidate = cv2.morphologyEx(hair_candidate, cv2.MORPH_OPEN, kernel, iterations=1)

    hair_mask = (hair_candidate * 255).astype(np.uint8)

    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(hair_mask, connectivity=8)
    if num_labels > 1:
        largest_label = 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])
        hair_mask = np.where(labels == largest_label, 255, 0).astype(np.uint8)

    return hair_mask


def _create_not_skin_mask(img_rgb: np.ndarray) -> np.ndarray:
    """Create mask of pixels that are NOT skin-like in color."""
    import cv2

    h, w = img_rgb.shape[:2]
    skin_mask = np.zeros((h, w), dtype=np.float32)

    ycrcb = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2YCrCb)
    cr, cb = ycrcb[:, :, 1], ycrcb[:, :, 2]
    skin_mask[(cr > 133) & (cr < 173) & (cb > 77) & (cb < 127)] = 1.0

    hsv = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2HSV)
    h_channel = hsv[:, :, 0]
    s_channel = hsv[:, :, 1]
    skin_hsv = (h_channel < 35) | (h_channel > 170)
    skin_mask[skin_hsv & (s_channel > 20)] = 1.0

    not_skin = 1.0 - np.clip(skin_mask, 0, 1)
    return not_skin


def _extract_hair_color(img_rgb: np.ndarray, hair_mask: np.ndarray) -> list[float]:
    """Extract dominant hair color from masked region."""
    h, w = img_rgb.shape[:2]

    hair_pixels = img_rgb[hair_mask > 127]

    if len(hair_pixels) < 50:
        print("[HairSeg] Insufficient hair pixels, using upper region fallback")
        upper_region = img_rgb[:h // 2]
        dark_mask = np.mean(upper_region, axis=2) < 80
        if dark_mask.sum() > 100:
            hair_pixels = upper_region[dark_mask]
        else:
            return [0.22, 0.16, 0.12]

    hair_pixels_f = hair_pixels.astype(np.float32) / 255.0

    brightness = np.mean(hair_pixels_f, axis=1)
    mid_bright_idx = np.argsort(brightness)[len(brightness) // 2]
    selected = hair_pixels_f[mid_bright_idx : mid_bright_idx + min(500, len(hair_pixels_f) - mid_bright_idx)]

    if len(selected) == 0:
        return [0.22, 0.16, 0.12]

    avg_color = selected.mean(axis=0)

    r, g, b = float(avg_color[0]), float(avg_color[1]), float(avg_color[2])
    lum = 0.299 * r + 0.587 * g + 0.114 * b

    if lum < 0.12:
        scale = 0.14 / max(lum, 0.02)
        r, g, b = r * scale, g * scale, b * scale

    return [
        float(np.clip(r, 0.08, 0.40)),
        float(np.clip(g, 0.05, 0.32)),
        float(np.clip(b, 0.03, 0.25)),
    ]


def _compute_confidence(hair_mask: np.ndarray, img_rgb: np.ndarray) -> float:
    """Compute confidence score for hair detection."""
    h, w = img_rgb.shape[:2]
    hair_pixels = np.count_nonzero(hair_mask > 127)
    upper_area = (h // 2) * w
    hair_ratio = hair_pixels / max(upper_area, 1)

    if hair_ratio < 0.01:
        return 0.3
    elif hair_ratio < 0.05:
        return 0.6
    elif hair_ratio < 0.15:
        return 0.85
    else:
        return 0.75


def detect_hair_style(hair_mask: np.ndarray, img_shape: tuple[int, int]) -> str:
    """Detect hair style: 'long' or 'short' based on mask geometry.

    Long hair typically extends further down in the mask.
    """
    h, w = img_shape
    hair_rows = np.where(hair_mask > 127)[0]

    if len(hair_rows) == 0:
        return "medium"

    hair_top = hair_rows.min()
    hair_bottom = hair_rows.max()
    hair_height = hair_bottom - hair_top

    upper_height = h // 2
    height_ratio = hair_height / max(upper_height, 1)

    if height_ratio > 0.8:
        return "long"
    elif height_ratio < 0.35:
        return "short"
    else:
        return "medium"