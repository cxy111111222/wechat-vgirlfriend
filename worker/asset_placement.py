"""在 Blender 场景中导入并放置本地 glTF 资产。"""

from __future__ import annotations

from pathlib import Path
from typing import Any


def import_gltf_asset(bpy, gltf_path: Path, collection_name: str) -> list[Any]:
    """导入 glTF，返回新加入场景的对象列表。"""
    before = {o.name for o in bpy.context.scene.objects}
    try:
        bpy.ops.import_scene.gltf(filepath=str(gltf_path))
    except Exception as exc:
        print(f"  gltf import failed {gltf_path}: {exc}")
        return []

    imported = [o for o in bpy.context.scene.objects if o.name not in before]
    if not imported:
        return []

    col = bpy.data.collections.get(collection_name)
    if col is None:
        col = bpy.data.collections.new(collection_name)
        bpy.context.scene.collection.children.link(col)

    for obj in imported:
        for c in list(obj.users_collection):
            c.objects.unlink(obj)
        col.objects.link(obj)

    return imported


def _mesh_bounds(bpy, objects: list[Any]) -> tuple[float, float, float, float, float, float] | None:
    from mathutils import Vector

    mins = [1e9, 1e9, 1e9]
    maxs = [-1e9, -1e9, -1e9]
    found = False
    for o in objects:
        if o.type != "MESH":
            continue
        for corner in o.bound_box:
            w = o.matrix_world @ Vector(corner)
            found = True
            mins[0] = min(mins[0], w.x)
            mins[1] = min(mins[1], w.y)
            mins[2] = min(mins[2], w.z)
            maxs[0] = max(maxs[0], w.x)
            maxs[1] = max(maxs[1], w.y)
            maxs[2] = max(maxs[2], w.z)
    if not found:
        return None
    return mins[0], mins[1], mins[2], maxs[0], maxs[1], maxs[2]


def normalize_import_scale(bpy, objects: list[Any], target_height_m: float = 3.0) -> None:
    """将导入物体缩放到合理高度（Poly Haven 尺寸不一）。"""
    if not objects:
        return
    bounds = _mesh_bounds(bpy, objects)
    if not bounds:
        return
    _, _, zmin, _, _, zmax = bounds
    height = zmax - zmin
    if height < 1e-6:
        return
    if height > target_height_m * 4 or height < 0.08:
        factor = target_height_m / height
        root = objects[0]
        while root.parent:
            root = root.parent
        root.scale = (factor, factor, factor)


def place_imported_at(
    bpy,
    objects: list[Any],
    xy: tuple[float, float],
    z_rot: float,
    parent_name: str,
) -> Any:
    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(xy[0], xy[1], 0))
    parent = bpy.context.active_object
    parent.name = parent_name
    parent.rotation_euler = (0, 0, z_rot)

    for obj in objects:
        obj.parent = parent
        obj.matrix_parent_inverse = parent.matrix_world.inverted()

    bounds = _mesh_bounds(bpy, objects)
    if bounds:
        _, _, zmin, _, _, _ = bounds
        if zmin < -0.01:
            parent.location.z -= zmin

    return parent
