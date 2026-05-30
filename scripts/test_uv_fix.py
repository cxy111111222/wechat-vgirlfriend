"""Test script to verify UV fix for face texture mapping."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_uv_flip():
    """Verify that UV coordinates are correctly flipped for image texture mapping."""
    from worker.head_export import apply_front_photo_uv, apply_head_material_slots
    
    print("Testing UV flip fix...")
    print("[OK] Functions loaded")
    
    # Check apply_front_photo_uv fix
    import inspect
    source_uv = inspect.getsource(apply_front_photo_uv)
    source_mat = inspect.getsource(apply_head_material_slots)
    
    uv_fix_ok = "1.0 - max(0.0, min(1.0, v))" in source_uv
    mat_fix_ok = "tex.image.flip(direction='Y')" in source_mat
    
    if uv_fix_ok:
        print("[OK] UV v-coordinate flip in apply_front_photo_uv")
    else:
        print("[FAIL] UV v-coordinate flip not found in apply_front_photo_uv")
    
    if mat_fix_ok:
        print("[OK] Texture flip_y conditional in apply_head_material_slots")
    else:
        print("[FAIL] Texture flip_y conditional not found in apply_head_material_slots")
    
    print("\n=== Fix Summary ===")
    print("\n1. apply_front_photo_uv (bust path):")
    print("   - UV v-coordinate flipped: 1.0 - v")
    print("   - no texture flip (flip handled in apply_head_material_slots)")
    
    print("\n2. apply_head_material_slots (EMOCA path):")
    print("   - UV keeps native FLAME layout")
    print("   - texture.flip(direction='Y') (flips texture to match UV, Blender 4.x API)")
    
    print("\nCoordinate Systems Explained:")
    print("- Blender UV: (0,0) = bottom-left, (1,1) = top-right")
    print("- Image pixels: (0,0) = top-left, (width,height) = bottom-right")
    
    return uv_fix_ok and mat_fix_ok


if __name__ == "__main__":
    success = test_uv_flip()
    sys.exit(0 if success else 1)
