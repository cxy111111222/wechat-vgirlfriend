"""
Scene DSL → Blender scene (runs inside Blender Python / bpy).
"""

from __future__ import annotations

import json
import math
import random
from pathlib import Path
from typing import Any

# Species visual presets (procedural placeholders until GN templates exist)
from dsl_enums import PROP_KINDS, SPECIES as SPECIES_ENUM

LOCKED_OBJECT_PREFIXES = ("Ground", "Curve_", "Camera", "Light")

SPECIES_STYLE: dict[str, dict[str, Any]] = {
    "cherry_blossom": {"trunk_h": (2.8, 4.5), "canopy": (1.2, 2.0), "color": (0.95, 0.75, 0.82, 1.0)},
    "lavender": {"trunk_h": (0.35, 0.55), "canopy": (0.12, 0.18), "color": (0.55, 0.45, 0.75, 1.0)},
    "rose": {"trunk_h": (0.5, 0.9), "canopy": (0.18, 0.28), "color": (0.85, 0.2, 0.35, 1.0)},
    "sunflower": {"trunk_h": (1.2, 1.8), "canopy": (0.45, 0.65), "color": (0.95, 0.82, 0.15, 1.0)},
    "tulip": {"trunk_h": (0.4, 0.7), "canopy": (0.14, 0.22), "color": (0.9, 0.35, 0.4, 1.0)},
}


class SceneContext:
    def __init__(self, bpy, assets_root: Path | None = None) -> None:
        self.bpy = bpy
        self.assets_root = assets_root
        self.curves: dict[str, Any] = {}
        self.objects_by_id: dict[str, Any] = {}
        self.flower_collections: dict[str, list[Any]] = {}
        self.prop_collections: dict[str, list[Any]] = {}
        self.inventory: dict[str, int] = {}
        self.environment: str | None = None
        self.rng = random.Random(42)

    def collection(self, name: str):
        bpy = self.bpy
        if name in bpy.data.collections:
            return bpy.data.collections[name]
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
        return col


def _discover_existing_scene(ctx: SceneContext) -> None:
    """Register curves / flowers / props already in an opened .blend (enrich mode)."""
    bpy = ctx.bpy
    for obj in bpy.data.objects:
        if obj.name == "Ground":
            ctx.objects_by_id["Ground"] = obj
            ctx.environment = ctx.environment or "spring_meadow_overcast"
        if obj.name.startswith("Curve_"):
            curve_id = obj.name.replace("Curve_", "", 1)
            ctx.curves[curve_id] = obj
            ctx.objects_by_id[curve_id] = obj
        if obj.type != "EMPTY" or "_" not in obj.name:
            continue
        parts = obj.name.split("_")
        if len(parts) < 2 or not parts[-1].isdigit():
            continue
        key = "_".join(parts[:-1])
        ctx.objects_by_id[obj.name] = obj
        if key in SPECIES_ENUM:
            ctx.flower_collections.setdefault(key, []).append(obj)
            ctx.inventory[key] = ctx.inventory.get(key, 0) + 1
        elif key in PROP_KINDS:
            ctx.prop_collections.setdefault(key, []).append(obj)
            ctx.inventory[key] = ctx.inventory.get(key, 0) + 1


def execute_operations(bpy, scene_dsl: dict[str, Any], assets_root: Path | None = None) -> dict[str, Any]:
    ctx = SceneContext(bpy, assets_root=assets_root)
    mode = scene_dsl.get("mode", "create")
    if mode == "enrich":
        _discover_existing_scene(ctx)

    skip_on_enrich = frozenset({"add_environment", "add_curve", "set_camera"})
    summary_ops: list[dict[str, Any]] = []

    for op in scene_dsl.get("operations", []):
        kind = op.get("op")
        if mode == "enrich" and kind in skip_on_enrich:
            if kind == "add_curve":
                curve_id = op.get("id", "path_main")
                if curve_id not in ctx.curves:
                    for obj in bpy.data.objects:
                        if obj.name == f"Curve_{curve_id}":
                            ctx.curves[curve_id] = obj
                            break
            print(f"  enrich skip: {kind}")
            continue
        handler = {
            "add_environment": _op_environment,
            "update_environment": _op_update_environment,
            "add_curve": _op_curve,
            "spawn_flower": _op_spawn_flower,
            "spawn_prop": _op_spawn_prop,
            "set_camera": _op_camera,
            "add_animation": _op_animation,
            "add_particles": _op_particles,
            "place_asset": _op_place_asset,
            "remove": _op_remove,
        }.get(kind)
        if handler:
            handler(ctx, op)
            summary_ops.append({"op": kind, **{k: op[k] for k in op if k != "op"}})
        else:
            print(f"  skip unknown op: {kind}")

    _refresh_inventory(ctx)
    _ensure_scene_lights(bpy)

    return {
        "object_count": len(bpy.context.scene.objects),
        "operations": summary_ops,
        "species": list(ctx.flower_collections.keys()),
        "kinds": list(ctx.flower_collections.keys()) + list(ctx.prop_collections.keys()),
        "inventory": dict(ctx.inventory),
        "environment": ctx.environment,
        "curve_ids": list(ctx.curves.keys()),
        "locked_ids": [o.name for o in bpy.data.objects if _is_locked_name(o.name)],
    }


def _op_environment(ctx: SceneContext, op: dict) -> None:
    bpy = ctx.bpy
    preset = op.get("preset", "spring_meadow_overcast")
    col = ctx.collection("Environment")

    bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
    ground = bpy.context.active_object
    ground.name = "Ground"
    ground_colors = {
        "forest_floor": (0.22, 0.32, 0.18, 1.0),
        "urban_plaza": (0.45, 0.45, 0.48, 1.0),
        "beach_sand": (0.82, 0.75, 0.55, 1.0),
        "courtyard_stone": (0.55, 0.52, 0.5, 1.0),
        "autumn_path_warm": (0.55, 0.42, 0.28, 1.0),
        "winter_snow_soft": (0.92, 0.93, 0.95, 1.0),
    }
    mat = _mat(bpy, "GroundMat", ground_colors.get(preset, (0.35, 0.52, 0.32, 1.0)))
    ground.data.materials.append(mat)
    col.objects.link(ground)
    bpy.context.scene.collection.objects.unlink(ground)

    world = bpy.context.scene.world
    if world is None:
        world = bpy.data.worlds.new("World")
        bpy.context.scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        if preset == "summer_garden_bright":
            bg.inputs["Color"].default_value = (0.55, 0.72, 0.95, 1.0)
            bg.inputs["Strength"].default_value = 1.2
        elif preset == "winter_snow_soft":
            bg.inputs["Color"].default_value = (0.85, 0.88, 0.92, 1.0)
            bg.inputs["Strength"].default_value = 0.9
        elif preset == "beach_sand":
            bg.inputs["Color"].default_value = (0.65, 0.82, 0.95, 1.0)
            bg.inputs["Strength"].default_value = 1.1
        elif preset == "forest_floor":
            bg.inputs["Color"].default_value = (0.5, 0.58, 0.62, 1.0)
            bg.inputs["Strength"].default_value = 0.75
        elif preset == "urban_plaza":
            bg.inputs["Color"].default_value = (0.62, 0.65, 0.7, 1.0)
            bg.inputs["Strength"].default_value = 0.9
        else:
            bg.inputs["Color"].default_value = (0.72, 0.78, 0.85, 1.0)
            bg.inputs["Strength"].default_value = 0.85

    if preset in ("spring_meadow_overcast", "forest_floor"):
        _fog(ctx, 0.02, (0.9, 0.92, 0.95, 1.0))

    ctx.environment = preset
    ctx.objects_by_id["Ground"] = ground


def _op_update_environment(ctx: SceneContext, op: dict) -> None:
    bpy = ctx.bpy
    preset = op.get("preset", "spring_meadow_overcast")
    ground = bpy.data.objects.get("Ground")
    if ground is None:
        _op_environment(ctx, op)
        return
    ground_colors = {
        "forest_floor": (0.22, 0.32, 0.18, 1.0),
        "urban_plaza": (0.45, 0.45, 0.48, 1.0),
        "beach_sand": (0.82, 0.75, 0.55, 1.0),
        "courtyard_stone": (0.55, 0.52, 0.5, 1.0),
        "autumn_path_warm": (0.55, 0.42, 0.28, 1.0),
        "winter_snow_soft": (0.92, 0.93, 0.95, 1.0),
        "spring_meadow_overcast": (0.35, 0.52, 0.32, 1.0),
        "summer_garden_bright": (0.4, 0.58, 0.35, 1.0),
    }
    rgba = ground_colors.get(preset, (0.35, 0.52, 0.32, 1.0))
    if ground.data.materials:
        mat = ground.data.materials[0]
        bsdf = mat.node_tree.nodes.get("Principled BSDF") if mat.use_nodes else None
        if bsdf:
            bsdf.inputs["Base Color"].default_value = rgba
    else:
        ground.data.materials.append(_mat(bpy, "GroundMat", rgba))

    world = bpy.context.scene.world
    if world and world.use_nodes:
        bg = world.node_tree.nodes.get("Background")
        if bg:
            if preset == "winter_snow_soft":
                bg.inputs["Color"].default_value = (0.85, 0.88, 0.92, 1.0)
            elif preset == "beach_sand":
                bg.inputs["Color"].default_value = (0.65, 0.82, 0.95, 1.0)
            elif preset == "autumn_path_warm":
                bg.inputs["Color"].default_value = (0.75, 0.7, 0.65, 1.0)
            else:
                bg.inputs["Color"].default_value = (0.72, 0.78, 0.85, 1.0)
    ctx.environment = preset


def _fog(ctx: SceneContext, density: float, color: tuple) -> None:
    bpy = ctx.bpy
    world = bpy.context.scene.world
    if not world.use_nodes:
        return
    nt = world.node_tree
    nodes, links = nt.nodes, nt.links
    out = nodes.get("World Output")
    if not out:
        return
    vol = nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Density"].default_value = density
    vol.inputs["Color"].default_value = color
    links.new(vol.outputs["Volume"], out.inputs["Volume"])


def _op_curve(ctx: SceneContext, op: dict) -> None:
    bpy = ctx.bpy
    curve_id = op.get("id", "path_main")
    length_m = float(op.get("length_m", 20))
    preset = op.get("preset", "gentle_s_curve")
    col = ctx.collection("Paths")

    curve_data = bpy.data.curves.new(name=f"Curve_{curve_id}", type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.resolution_u = 24
    curve_data.bevel_depth = 0.12
    curve_data.bevel_resolution = 2
    curve_data.fill_mode = "FULL"
    spline = curve_data.splines.new("BEZIER")
    spline.bezier_points.add(3)
    p0, p1, p2, p3 = spline.bezier_points

    if preset == "straight_path":
        p0.co = (-length_m / 2, 0, 0)
        p3.co = (length_m / 2, 0, 0)
        p1.co = p0.co + (length_m / 3, 0, 0)
        p2.co = p3.co - (length_m / 3, 0, 0)
    else:
        p0.co = (-length_m / 2, -length_m * 0.15, 0)
        p3.co = (length_m / 2, length_m * 0.15, 0)
        p1.co = (-length_m / 6, length_m * 0.25, 0)
        p2.co = (length_m / 6, -length_m * 0.2, 0)

    path_mat = _mat(bpy, "PathMat", (0.42, 0.4, 0.38, 1.0), roughness=0.85)
    curve_data.materials.append(path_mat)

    curve_obj = bpy.data.objects.new(f"Curve_{curve_id}", curve_data)
    bpy.context.scene.collection.objects.link(curve_obj)
    curve_obj.location = (0, 0, 0.02)
    data = curve_data

    col.objects.link(curve_obj)
    bpy.context.scene.collection.objects.unlink(curve_obj)
    ctx.curves[curve_id] = curve_obj
    ctx.objects_by_id[curve_id] = curve_obj


def _op_spawn_flower(ctx: SceneContext, op: dict) -> None:
    species = op.get("species", "cherry_blossom")
    count = int(op.get("count", 5))
    layout = op.get("layout", {"type": "scatter", "area_m2": 30})
    if _spawn_via_library(ctx, layout, count, kind="bush", species=species):
        return

    variant = op.get("variant", {})
    h_range = variant.get("height_m", SPECIES_STYLE.get(species, {}).get("trunk_h", (1.0, 2.0)))

    col = ctx.collection(f"flowers/{species}")
    instances: list[Any] = []
    positions = _layout_positions(ctx, layout, count)

    for i, (x, y, z_rot) in enumerate(positions):
        height = ctx.rng.uniform(h_range[0], h_range[1]) if isinstance(h_range, (list, tuple)) else float(h_range)
        obj = _make_flower(ctx, species, height, (x, y, 0), z_rot, i)
        if obj.name not in col.objects:
            col.objects.link(obj)
        instances.append(obj)

    ctx.flower_collections.setdefault(species, []).extend(instances)
    ctx.inventory[species] = ctx.inventory.get(species, 0) + len(instances)
    for obj in instances:
        ctx.objects_by_id[obj.name] = obj


def _op_spawn_prop(ctx: SceneContext, op: dict) -> None:
    kind = op.get("kind", "rock")
    count = int(op.get("count", 5))
    layout = op.get("layout", {"type": "scatter", "area_m2": 40})
    if _spawn_via_library(ctx, layout, count, kind=kind):
        return

    col = ctx.collection(f"props/{kind}")
    positions = _layout_positions(ctx, layout, count)
    instances = []
    for i, (x, y, z_rot) in enumerate(positions):
        obj = _make_prop(ctx, kind, (x, y, 0), z_rot, i)
        if obj.name not in col.objects:
            col.objects.link(obj)
        instances.append(obj)
    ctx.prop_collections.setdefault(kind, []).extend(instances)
    ctx.inventory[kind] = ctx.inventory.get(kind, 0) + len(instances)
    for obj in instances:
        ctx.objects_by_id[obj.name] = obj


def _layout_positions(ctx: SceneContext, layout: dict, count: int) -> list[tuple[float, float, float]]:
    ltype = layout.get("type", "scatter")
    if ltype == "along_curve":
        curve_id = layout.get("curve_id", "path_main")
        curve_obj = ctx.curves.get(curve_id)
        if not curve_obj:
            return _scatter_positions(ctx, count, 40)
        spacing = float(layout.get("spacing_m", 2.0))
        side = layout.get("side", "both")
        return _positions_along_curve(ctx, curve_obj, count, spacing, side)

    area = float(layout.get("area_m2", 30))
    return _scatter_positions(ctx, count, area)


def _scatter_positions(ctx: SceneContext, count: int, area_m2: float) -> list[tuple[float, float, float]]:
    side = math.sqrt(area_m2)
    out = []
    for _ in range(count):
        x = ctx.rng.uniform(-side / 2, side / 2)
        y = ctx.rng.uniform(-side / 2, side / 2)
        rot = ctx.rng.uniform(0, math.pi * 2)
        out.append((x, y, rot))
    return out


def _positions_along_curve(
    ctx: SceneContext, curve_obj, count: int, spacing: float, side: str
) -> list[tuple[float, float, float]]:
    bpy = ctx.bpy
    depsgraph = bpy.context.evaluated_depsgraph_get()
    eval_obj = curve_obj.evaluated_get(depsgraph)
    mesh = eval_obj.to_mesh()
    try:
        verts = [eval_obj.matrix_world @ v.co for v in mesh.vertices]
    finally:
        eval_obj.to_mesh_clear()

    if len(verts) < 2:
        return _scatter_positions(ctx, count, 20)

    # Resample polyline
    pts: list[Any] = []
    for i in range(len(verts) - 1):
        a, b = verts[i], verts[i + 1]
        seg_len = (b - a).length
        steps = max(1, int(seg_len / max(spacing * 0.5, 0.5)))
        for s in range(steps):
            t = s / steps
            pts.append(a.lerp(b, t))

    if not pts:
        return _scatter_positions(ctx, count, 20)

    step = max(1, len(pts) // max(count, 1))
    out = []
    offset_signs = {"left": [-1], "right": [1], "both": [-1, 1]}.get(side, [-1, 1])

    idx = 0
    for _ in range(count):
        p = pts[min(idx, len(pts) - 1)]
        idx += step
        tangent_idx = min(idx, len(pts) - 1)
        tangent = (pts[tangent_idx] - p).normalized() if tangent_idx != min(idx - step, 0) else pts[1] - pts[0]
        from mathutils import Vector

        normal = tangent.cross(Vector((0, 0, 1))).normalized()
        sign = ctx.rng.choice(offset_signs)
        offset = normal * ctx.rng.uniform(1.5, 3.5) * sign
        pos = p + offset
        rot = math.atan2(tangent.y, tangent.x)
        out.append((pos.x, pos.y, rot))
    return out


def _make_flower(ctx: SceneContext, species: str, height: float, xy: tuple, z_rot: float, index: int):
    bpy = ctx.bpy
    style = SPECIES_STYLE.get(species, SPECIES_STYLE["cherry_blossom"])
    x, y, _ = xy
    parent_name = f"{species}_{index}"

    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(x, y, 0))
    parent = bpy.context.active_object
    parent.name = parent_name
    parent.rotation_euler = (0, 0, z_rot)

    bpy.ops.mesh.primitive_cylinder_add(
        radius=0.08 if species != "sunflower" else 0.12,
        depth=height * 0.55,
        location=(0, 0, height * 0.275),
    )
    trunk = bpy.context.active_object
    trunk.name = f"{species}_{index}_trunk"
    trunk.data.materials.append(_mat(bpy, f"{species}_trunk_mat", (0.35, 0.22, 0.12, 1.0)))
    trunk.parent = parent

    canopy_r = ctx.rng.uniform(style["canopy"][0], style["canopy"][1])
    canopy_mat = _mat(bpy, f"{species}_canopy_mat", style["color"], roughness=0.55)
    canopy_offsets = [(0, 0, height * 0.55 + canopy_r * 0.6)]
    if species == "cherry_blossom":
        canopy_offsets.extend(
            [
                (0.2, 0.05, height * 0.52 + canopy_r * 0.45),
                (-0.18, 0.1, height * 0.54 + canopy_r * 0.4),
                (0.05, -0.2, height * 0.5 + canopy_r * 0.42),
            ]
        )
    for ci, (ox, oy, oz) in enumerate(canopy_offsets):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=canopy_r * (0.55 if ci else 1.0), location=(ox, oy, oz))
        canopy = bpy.context.active_object
        canopy.name = f"{species}_{index}_canopy_{ci}"
        canopy.data.materials.append(canopy_mat)
        if species == "lavender" and ci == 0:
            canopy.scale = (0.4, 0.4, 1.2)
        canopy.parent = parent

    return parent


def _make_prop(ctx: SceneContext, kind: str, xy: tuple, z_rot: float, index: int):
    bpy = ctx.bpy
    x, y, _ = xy
    name = f"{kind}_{index}"

    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(x, y, 0))
    parent = bpy.context.active_object
    parent.name = name
    parent.rotation_euler = (0, 0, z_rot)

    wood = (0.4, 0.28, 0.15, 1.0)
    stone = (0.5, 0.5, 0.52, 1.0)
    green = (0.28, 0.48, 0.22, 1.0)
    metal = (0.35, 0.38, 0.42, 1.0)

    if kind in ("pine_tree", "broad_tree", "palm_tree"):
        h = ctx.rng.uniform(3.5, 6.0) if kind != "palm_tree" else ctx.rng.uniform(4.0, 5.5)
        bpy.ops.mesh.primitive_cylinder_add(radius=0.1, depth=h * 0.5, location=(0, 0, h * 0.25))
        trunk = bpy.context.active_object
        trunk.data.materials.append(_mat(bpy, "trunk_mat", wood))
        trunk.parent = parent
        if kind == "palm_tree":
            bpy.ops.mesh.primitive_uv_sphere_add(radius=1.2, location=(0, 0, h * 0.7))
            top = bpy.context.active_object
            top.scale = (1.5, 1.5, 0.35)
            top.data.materials.append(_mat(bpy, "palm_mat", green))
            top.parent = parent
        elif kind == "pine_tree":
            for layer, (z, r, d) in enumerate([(h * 0.55, 0.9, 1.8), (h * 0.72, 0.75, 1.5), (h * 0.88, 0.55, 1.2)]):
                bpy.ops.mesh.primitive_cone_add(radius1=r, depth=d, location=(0, 0, z))
                cone = bpy.context.active_object
                cone.data.materials.append(_mat(bpy, "pine_mat", (0.12, 0.38, 0.18, 1.0)))
                cone.parent = parent
        elif kind == "broad_tree":
            bpy.ops.mesh.primitive_uv_sphere_add(radius=ctx.rng.uniform(1.0, 1.6), location=(0, 0, h * 0.65))
            crown = bpy.context.active_object
            crown.data.materials.append(_mat(bpy, "tree_mat", green))
            crown.parent = parent
    elif kind in ("rock", "boulder"):
        r = ctx.rng.uniform(0.3, 0.9) if kind == "rock" else ctx.rng.uniform(0.8, 1.5)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=(0, 0, r * 0.4))
        rock = bpy.context.active_object
        rock.scale = (ctx.rng.uniform(0.8, 1.3), ctx.rng.uniform(0.7, 1.2), ctx.rng.uniform(0.5, 0.9))
        rock.data.materials.append(_mat(bpy, "rock_mat", stone))
        rock.parent = parent
    elif kind == "bush":
        bpy.ops.mesh.primitive_uv_sphere_add(radius=ctx.rng.uniform(0.35, 0.55), location=(0, 0, 0.3))
        bush = bpy.context.active_object
        bush.scale = (1.1, 1.1, 0.7)
        bush.data.materials.append(_mat(bpy, "bush_mat", green))
        bush.parent = parent
    elif kind == "bench":
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.25))
        seat = bpy.context.active_object
        seat.scale = (1.2, 0.4, 0.08)
        seat.data.materials.append(_mat(bpy, "bench_mat", wood))
        seat.parent = parent
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, -0.35, 0.55))
        back = bpy.context.active_object
        back.scale = (1.2, 0.08, 0.35)
        back.data.materials.append(_mat(bpy, "bench_mat", wood))
        back.parent = parent
    elif kind == "street_lamp":
        bpy.ops.mesh.primitive_cylinder_add(radius=0.05, depth=3.2, location=(0, 0, 1.6))
        pole = bpy.context.active_object
        pole.data.materials.append(_mat(bpy, "pole_mat", metal))
        pole.parent = parent
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.18, location=(0, 0, 3.3))
        bulb = bpy.context.active_object
        bulb.data.materials.append(_mat(bpy, "bulb_mat", (0.95, 0.9, 0.55, 1.0)))
        bulb.parent = parent
    elif kind == "pavilion":
        for i, (px, py, pz, sx, sy, sz) in enumerate(
            [
                (-1.2, -1.2, 1.5, 0.12, 0.12, 1.5),
                (1.2, -1.2, 1.5, 0.12, 0.12, 1.5),
                (-1.2, 1.2, 1.5, 0.12, 0.12, 1.5),
                (1.2, 1.2, 1.5, 0.12, 0.12, 1.5),
                (0, 0, 2.8, 2.8, 2.8, 0.1),
            ]
        ):
            bpy.ops.mesh.primitive_cube_add(size=1, location=(px, py, pz))
            part = bpy.context.active_object
            part.scale = (sx, sy, sz)
            part.data.materials.append(_mat(bpy, "pav_mat", wood if i < 4 else (0.55, 0.35, 0.25, 1.0)))
            part.parent = parent
    elif kind == "fence":
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.4))
        post = bpy.context.active_object
        post.scale = (0.08, 0.08, 0.8)
        post.data.materials.append(_mat(bpy, "fence_mat", wood))
        post.parent = parent
    elif kind == "grass_patch":
        for g in range(5):
            bpy.ops.mesh.primitive_cylinder_add(
                radius=0.02, depth=ctx.rng.uniform(0.15, 0.35), location=(ctx.rng.uniform(-0.3, 0.3), ctx.rng.uniform(-0.3, 0.3), 0.1)
            )
            blade = bpy.context.active_object
            blade.data.materials.append(_mat(bpy, "grass_mat", green))
            blade.parent = parent
    elif kind == "pond":
        bpy.ops.mesh.primitive_cylinder_add(radius=ctx.rng.uniform(2.0, 4.0), depth=0.08, location=(0, 0, 0.02))
        water = bpy.context.active_object
        water.data.materials.append(_mat(bpy, "water_mat", (0.2, 0.45, 0.75, 1.0)))
        water.parent = parent
    elif kind == "low_wall":
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.35))
        wall = bpy.context.active_object
        wall.scale = (ctx.rng.uniform(1.5, 3.0), 0.25, 0.35)
        wall.data.materials.append(_mat(bpy, "wall_mat", stone))
        wall.parent = parent
    elif kind == "building_block":
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, ctx.rng.uniform(2.0, 4.5)))
        bld = bpy.context.active_object
        bld.scale = (ctx.rng.uniform(1.2, 2.5), ctx.rng.uniform(1.0, 2.0), ctx.rng.uniform(2.5, 5.0))
        bld.data.materials.append(_mat(bpy, "bld_mat", (0.55, 0.52, 0.5, 1.0)))
        bld.parent = parent
    elif kind == "path_marker":
        bpy.ops.mesh.primitive_cylinder_add(radius=0.08, depth=0.6, location=(0, 0, 0.3))
        post = bpy.context.active_object
        post.data.materials.append(_mat(bpy, "marker_mat", metal))
        post.parent = parent
    else:
        bpy.ops.mesh.primitive_cube_add(size=0.5, location=(0, 0, 0.25))
        box = bpy.context.active_object
        box.data.materials.append(_mat(bpy, "prop_mat", stone))
        box.parent = parent

    return parent


def _op_camera(ctx: SceneContext, op: dict) -> None:
    bpy = ctx.bpy
    preset = op.get("preset", "path_overview")
    cam = bpy.context.scene.camera
    if cam is None:
        for obj in bpy.data.objects:
            if obj.type == "CAMERA":
                cam = obj
                bpy.context.scene.camera = cam
                break
    if cam is None:
        bpy.ops.object.camera_add()
        cam = bpy.context.active_object
        bpy.context.scene.camera = cam

    if preset == "close_up_flower":
        cam.location = (3, -3, 2)
        cam.rotation_euler = (1.2, 0, 0.9)
    elif preset == "wide_establishing":
        cam.location = (25, -25, 18)
        cam.rotation_euler = (1.05, 0, 0.78)
    elif preset == "forest_clearing":
        cam.location = (18, -18, 10)
        cam.rotation_euler = (1.08, 0, 0.78)
    elif preset == "urban_corner":
        cam.location = (16, -12, 7)
        cam.rotation_euler = (1.15, 0, 0.85)
    else:
        cam.location = (14, -14, 9)
        cam.rotation_euler = (1.1, 0, 0.78)


def _op_animation(ctx: SceneContext, op: dict) -> None:
    bpy = ctx.bpy
    target = op.get("target", "")
    strength = float(op.get("strength", 0.3))
    species = target.split("/")[1] if "/" in target else None
    objs = []
    if target in ("scene/*", "scene/*", "*") or target.startswith("scene"):
        for group in ctx.flower_collections.values():
            objs.extend(group)
        for group in ctx.prop_collections.values():
            objs.extend(group)
    elif species and species in ctx.flower_collections:
        objs = ctx.flower_collections[species]
    elif species and species in ctx.prop_collections:
        objs = ctx.prop_collections[species]
    else:
        for group in ctx.flower_collections.values():
            objs.extend(group)
        for group in ctx.prop_collections.values():
            objs.extend(group)

    if not objs:
        return

    bpy.context.scene.frame_start = 1
    bpy.context.scene.frame_end = 60
    for obj in objs:
        obj.rotation_euler = (0, 0, obj.rotation_euler.z)
        obj.keyframe_insert("rotation_euler", frame=1)
        obj.rotation_euler = (strength * 0.15, 0, obj.rotation_euler.z + strength * 0.08)
        obj.keyframe_insert("rotation_euler", frame=30)
        obj.rotation_euler = (0, 0, obj.rotation_euler.z - strength * 0.08)
        obj.keyframe_insert("rotation_euler", frame=60)


def _op_particles(ctx: SceneContext, op: dict) -> None:
    _ = op
    print("  add_particles: skipped in Phase 1 (no bake)")


def _op_place_asset(ctx: SceneContext, op: dict) -> None:
    from pathlib import Path

    from worker.asset_library import pick_assets, resolve_asset_path

    asset_id = op.get("asset_id")
    kind = op.get("kind")
    tag = op.get("tag")
    count = int(op.get("count", 1))
    layout = op.get("layout", {"type": "scatter", "area_m2": 40})

    ids = pick_assets(
        assets_root=getattr(ctx, "assets_root", None),
        asset_id=asset_id,
        kind=kind,
        tag=tag,
        count=count,
        rng=ctx.rng,
    )
    if not ids:
        print(f"  place_asset: no catalog match kind={kind} tag={tag} id={asset_id}")
        if kind:
            _op_spawn_prop(ctx, {"kind": kind, "count": count, "layout": layout})
        return

    positions = _layout_positions(ctx, layout, len(ids))
    col_name = f"assets/{ids[0]}"

    for i, (aid, (x, y, z_rot)) in enumerate(zip(ids, positions)):
        gltf_path = resolve_asset_path(aid, assets_root=getattr(ctx, "assets_root", None))
        if not gltf_path:
            print(f"  place_asset: missing file for {aid}")
            continue
        from worker.asset_placement import import_gltf_asset, normalize_import_scale, place_imported_at

        imported = import_gltf_asset(ctx.bpy, Path(gltf_path), col_name)
        if not imported:
            continue
        target_h = 4.0 if kind in ("pine_tree", "broad_tree", "palm_tree") else 1.5
        normalize_import_scale(ctx.bpy, imported, target_height_m=target_h)
        parent = place_imported_at(
            ctx.bpy,
            imported,
            (x, y),
            z_rot,
            f"asset_{aid}_{i}",
        )
        ctx.objects_by_id[parent.name] = parent
        ctx.prop_collections.setdefault(f"asset:{aid}", []).append(parent)
        ctx.inventory[f"asset:{aid}"] = ctx.inventory.get(f"asset:{aid}", 0) + 1


def _refresh_inventory(ctx: SceneContext) -> None:
    inv: dict[str, int] = {}
    bpy = ctx.bpy
    for coll, store in ((ctx.flower_collections, inv), (ctx.prop_collections, inv)):
        for key in list(coll.keys()):
            alive = [o for o in coll[key] if o.name in bpy.data.objects]
            coll[key] = alive
            if alive:
                store[key] = len(alive)
    ctx.inventory = inv


def _is_locked_name(name: str) -> bool:
    if name == "Ground":
        return True
    return any(name.startswith(p) for p in LOCKED_OBJECT_PREFIXES)


def _op_remove(ctx: SceneContext, op: dict) -> None:
    bpy = ctx.bpy
    if op.get("locked"):
        return

    targets: list[Any] = []
    oid = op.get("id")
    if oid:
        obj = ctx.objects_by_id.get(oid) or bpy.data.objects.get(oid)
        if obj:
            targets.append(obj)
    filt = op.get("filter") or {}
    species = filt.get("species")
    kind = filt.get("kind")
    if species or kind:
        prefix = f"{species or kind}_"
        for obj in list(bpy.data.objects):
            if obj.type == "EMPTY" and obj.name.startswith(prefix) and not _is_locked_name(obj.name):
                targets.append(obj)

    removed_counts: dict[str, int] = {}
    seen: set[str] = set()
    for obj in targets:
        if _is_locked_name(obj.name) or obj.name in seen:
            continue
        seen.add(obj.name)
        key = "_".join(obj.name.split("_")[:-1]) if "_" in obj.name else obj.name
        _remove_object_tree(bpy, obj)
        removed_counts[key] = removed_counts.get(key, 0) + 1
        ctx.objects_by_id.pop(obj.name, None)

    for key, n in removed_counts.items():
        if key in ctx.inventory:
            ctx.inventory[key] = max(0, ctx.inventory[key] - n)
        for coll in (ctx.flower_collections, ctx.prop_collections):
            if key in coll:
                coll[key] = [o for o in coll[key] if o.name in bpy.data.objects]


def _remove_object_tree(bpy, root) -> None:
    children = list(root.children)
    for ch in children:
        _remove_object_tree(bpy, ch)
    try:
        bpy.data.objects.remove(root, do_unlink=True)
    except ReferenceError:
        pass


def _spawn_via_library(
    ctx: SceneContext,
    layout: dict,
    count: int,
    *,
    kind: str | None = None,
    species: str | None = None,
) -> bool:
    from worker.asset_library import has_assets, pick_assets

    if not has_assets(ctx.assets_root):
        return False
    probe = pick_assets(
        assets_root=ctx.assets_root,
        kind=kind,
        tag=species,
        count=1,
        rng=ctx.rng,
    )
    if not probe:
        return False
    _op_place_asset(
        ctx,
        {
            "kind": kind,
            "tag": species,
            "count": count,
            "layout": layout,
        },
    )
    return True


def _ensure_scene_lights(bpy) -> None:
    if any(o.type == "LIGHT" for o in bpy.data.objects):
        return
    bpy.ops.object.light_add(type="SUN", location=(10, -8, 16))
    sun = bpy.context.active_object
    sun.name = "Sun"
    sun.data.energy = 3.0
    sun.rotation_euler = (0.75, 0.15, 0.55)
    bpy.ops.object.light_add(type="AREA", location=(-6, 4, 9))
    fill = bpy.context.active_object
    fill.name = "FillLight"
    fill.data.energy = 120.0
    fill.data.size = 8.0


def _mat(bpy, name: str, rgba: tuple, *, roughness: float = 0.65) -> Any:
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Roughness"].default_value = roughness
    return mat


def export_outputs(bpy, output_dir: Path, export_cfg: dict, budget: dict | None = None) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    max_tris = int((budget or {}).get("max_triangles", 400_000))
    _enforce_triangle_budget(bpy, max_tris)

    blend_path = output_dir / "scene.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))

    glb_cfg = export_cfg.get("glb", {})
    preview_path = output_dir / "preview.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(preview_path),
        export_format="GLB",
        export_animations=glb_cfg.get("animations", True),
        export_apply=glb_cfg.get("apply_modifiers", True),
        export_lights=True,
    )
    scene_glb = output_dir / "scene.glb"
    if preview_path.exists():
        scene_glb.write_bytes(preview_path.read_bytes())

    thumb_path = output_dir / "thumb.png"
    _render_thumbnail(bpy, thumb_path)

    tri_count = sum(len(o.data.polygons) for o in bpy.context.scene.objects if getattr(o, "data", None) and hasattr(o.data, "polygons"))

    return {
        "blend_path": str(blend_path),
        "preview_path": str(preview_path),
        "glb_path": str(scene_glb),
        "thumb_path": str(thumb_path),
        "triangle_count": tri_count,
    }


def _render_thumbnail(bpy, thumb_path: Path) -> None:
    scene = bpy.context.scene
    for engine in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        try:
            scene.render.engine = engine
            break
        except Exception:
            continue
    scene.render.resolution_x = 512
    scene.render.resolution_y = 512
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(thumb_path)
    try:
        bpy.ops.render.render(write_still=True)
    except Exception as exc:
        print(f"  thumb render skipped: {exc}")


def _triangle_count(bpy) -> int:
    total = 0
    for obj in bpy.context.scene.objects:
        data = getattr(obj, "data", None)
        if data and hasattr(data, "polygons"):
            total += len(data.polygons)
    return total


def _enforce_triangle_budget(bpy, max_tris: int) -> None:
    """Drop newest prop/flower empties until under budget."""
    while _triangle_count(bpy) > max_tris:
        candidates = [
            o
            for o in bpy.context.scene.objects
            if o.type == "EMPTY" and not _is_locked_name(o.name) and "_" in o.name
        ]
        if not candidates:
            break
        candidates.sort(key=lambda o: o.name, reverse=True)
        _remove_object_tree(bpy, candidates[0])


def write_scene_summary(
    output_dir: Path,
    session_id: str,
    version: int,
    scene_dsl: dict,
    exec_summary: dict,
    export_meta: dict | None = None,
) -> None:
    summary = {
        "session_id": session_id,
        "version": version,
        "mode": scene_dsl.get("mode"),
        "operations": exec_summary.get("operations", []),
        "species": exec_summary.get("species", []),
        "kinds": exec_summary.get("kinds", exec_summary.get("species", [])),
        "inventory": exec_summary.get("inventory", {}),
        "environment": exec_summary.get("environment"),
        "curve_ids": exec_summary.get("curve_ids", []),
        "locked_ids": exec_summary.get("locked_ids", []),
        "object_count": exec_summary.get("object_count", 0),
        "triangle_count": (export_meta or {}).get("triangle_count"),
    }
    (output_dir / "scene.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
