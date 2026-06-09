"""Create assets/head/sample_head.glb (neutral bust placeholder)."""

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "head" / "sample_head.glb"


def main() -> None:
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=0.12, location=(0, 0, 1.35))
    head = bpy.context.active_object
    head.name = "Head"
    head.scale = (1.0, 0.85, 1.1)

    mat = bpy.data.materials.new("Skin")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.82, 0.68, 0.58, 1.0)
    head.data.materials.append(mat)

    if head.data.shape_keys is None:
        head.shape_key_add(name="Basis")
    sk = head.shape_key_add(name="jaw_open")
    for v in sk.data:
        v.co.z -= 0.006

    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(0, 0, 1.2))
    root = bpy.context.active_object
    root.name = "AvatarRoot"
    head.parent = root

    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 60
    root.rotation_euler = (0, 0, 0)
    root.keyframe_insert("rotation_euler", frame=1)
    root.rotation_euler = (0.02, 0, 0.01)
    root.keyframe_insert("rotation_euler", frame=30)
    root.rotation_euler = (0, 0, -0.01)
    root.keyframe_insert("rotation_euler", frame=60)
    if root.animation_data and root.animation_data.action:
        root.animation_data.action.name = "Idle"

    root.rotation_euler = (math.radians(90), 0, 0)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(OUT),
        export_format="GLB",
        export_animations=True,
        export_apply=True,
        export_morph=True,
    )
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
