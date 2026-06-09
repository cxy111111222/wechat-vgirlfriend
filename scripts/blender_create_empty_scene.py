"""Create assets/empty_scene.blend — run: blender -b -P scripts/blender_create_empty_scene.py"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "empty_scene.blend"


def main() -> None:
    import bpy

    bpy.ops.wm.read_homefile(use_empty=True)

    bpy.ops.object.camera_add(location=(12, -12, 7))
    cam = bpy.context.active_object
    cam.name = "Camera"
    cam.rotation_euler = (1.1, 0.0, 0.78)
    bpy.context.scene.camera = cam

    bpy.ops.object.light_add(type="SUN", location=(8, -6, 14))
    sun = bpy.context.active_object
    sun.name = "Sun"
    sun.data.energy = 2.5

    bpy.ops.object.light_add(type="AREA", location=(-6, 8, 5))
    fill = bpy.context.active_object
    fill.name = "Fill"
    fill.data.energy = 180
    fill.data.size = 8

    OUT.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT))
    print(f"Saved {OUT}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
