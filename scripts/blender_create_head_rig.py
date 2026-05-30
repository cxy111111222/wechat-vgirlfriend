"""Create assets/head/rig_templates/head_rig_v1.blend — canonical mesh + armature weights."""

from __future__ import annotations

import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "head" / "rig_templates" / "head_rig_v1.blend"


def _add_shape_keys(head) -> None:
    if head.data.shape_keys is None:
        head.shape_key_add(name="Basis")

    ys = [v.co.y for v in head.data.vertices]
    y_mid = sum(ys) / max(len(ys), 1)
    y_max = max(ys) if ys else y_mid

    jaw = head.shape_key_add(name="jaw_open")
    for v in jaw.data:
        if v.co.y < y_mid:
            v.co.y -= 0.008
            v.co.z -= 0.003

    blink = head.shape_key_add(name="blink")
    for v in blink.data:
        if v.co.y > y_max * 0.78 and abs(v.co.x) < 0.08:
            v.co.y -= 0.005

    vis_aa = head.shape_key_add(name="viseme_aa")
    for v in vis_aa.data:
        if v.co.y < y_mid:
            v.co.y -= 0.005
            v.co.z -= 0.002

    vis_o = head.shape_key_add(name="viseme_o")
    for v in vis_o.data:
        if abs(v.co.x) > 0.02 and v.co.y < y_mid:
            v.co.x *= 0.96

    vis_ee = head.shape_key_add(name="viseme_ee")
    for v in vis_ee.data:
        if abs(v.co.x) > 0.02 and v.co.y < y_mid:
            v.co.x *= 1.03


def _create_actions(arm) -> None:
    import bpy

    bpy.context.view_layer.objects.active = arm

    idle = bpy.data.actions.new("Idle")
    idle.use_fake_user = True
    arm.animation_data_create()
    arm.animation_data.action = idle
    arm.rotation_euler = (0, 0, 0)
    arm.keyframe_insert("rotation_euler", frame=1)
    arm.rotation_euler = (0.02, 0, 0.012)
    arm.keyframe_insert("rotation_euler", frame=30)
    arm.rotation_euler = (0, 0, -0.012)
    arm.keyframe_insert("rotation_euler", frame=60)

    nod = bpy.data.actions.new("Nod")
    nod.use_fake_user = True
    arm.animation_data.action = nod
    arm.rotation_euler = (0, 0, 0)
    arm.keyframe_insert("rotation_euler", frame=1)
    arm.rotation_euler = (0.22, 0, 0)
    arm.keyframe_insert("rotation_euler", frame=12)
    arm.rotation_euler = (0, 0, 0)
    arm.keyframe_insert("rotation_euler", frame=24)
    arm.animation_data.action = None


def main() -> None:
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)

    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=0.11, location=(0, 0, 0))
    head = bpy.context.active_object
    head.name = "HeadTemplate"
    head.scale = (0.82, 1.05, 0.92)
    bpy.ops.object.transform_apply(scale=True)

    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.shade_smooth()

    # Armature: root → neck → head (+ jaw for nod/talk)
    bpy.ops.object.armature_add(location=(0, -0.12, 0))
    arm = bpy.context.active_object
    arm.name = "AvatarArmature"
    bpy.ops.object.mode_set(mode="EDIT")
    bones = arm.data.edit_bones
    root = bones[0]
    root.name = "Root"
    root.head = (0, -0.12, 0)
    root.tail = (0, -0.06, 0)

    neck = bones.new("Neck")
    neck.head = root.tail
    neck.tail = (0, 0.0, 0)
    neck.parent = root

    head_bone = bones.new("Head")
    head_bone.head = neck.tail
    head_bone.tail = (0, 0.14, 0.02)
    head_bone.parent = neck

    jaw = bones.new("Jaw")
    jaw.head = (0, 0.02, 0.0)
    jaw.tail = (0, -0.04, 0.01)
    jaw.parent = head_bone

    bpy.ops.object.mode_set(mode="OBJECT")

    bpy.context.view_layer.objects.active = head
    head.select_set(True)
    arm.select_set(True)
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")

    # Re-normalize weights to Head bone dominant
    for vg in head.vertex_groups:
        if vg.name not in {"Head", "Neck", "Jaw", "Root"}:
            head.vertex_groups.remove(vg)

    _add_shape_keys(head)
    _create_actions(arm)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT))
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
