"""Blender: MediaPipe face mesh → textured bust GLB."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RIG_BLEND = ROOT / "assets" / "head" / "rig_templates" / "head_rig_v1.blend"


def _import_mesh(path: Path):
    import bpy

    before = {o.name for o in bpy.data.objects}
    ext = path.suffix.lower()
    if ext == ".obj":
        try:
            bpy.ops.wm.obj_import(filepath=str(path))
        except AttributeError:
            bpy.ops.import_scene.obj(filepath=str(path))
    elif ext in {".glb", ".gltf"}:
        bpy.ops.import_scene.gltf(filepath=str(path))
    else:
        raise ValueError(f"unsupported mesh: {path}")
    new_objs = [o for o in bpy.data.objects if o.name not in before and o.type == "MESH"]
    return new_objs[0] if new_objs else bpy.context.active_object


def _mesh_bounds(obj):
    return [obj.matrix_world @ v.co for v in obj.data.vertices]


def _local_bounds(obj):
    return [v.co.copy() for v in obj.data.vertices]


def _fill_boundary_holes(obj) -> None:
    """Close the open MediaPipe face oval so the mesh is not a hollow mask."""
    import bmesh

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    boundary = [e for e in bm.edges if e.is_boundary]
    if boundary:
        bmesh.ops.holes_fill(bm, edges=boundary, sides=4)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def _clean_mesh(obj) -> None:
    import bpy

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=0.0003)
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.shade_smooth()
    if hasattr(obj.data, "use_auto_smooth"):
        obj.data.use_auto_smooth = True
        obj.data.auto_smooth_angle = 0.872665


def _solidify_face(face, thickness: float = 0.014) -> None:
    import bpy

    bpy.ops.object.select_all(action="DESELECT")
    face.select_set(True)
    bpy.context.view_layer.objects.active = face
    mod = face.modifiers.new("Solidify", "SOLIDIFY")
    mod.thickness = thickness
    mod.offset = 1.0
    bpy.ops.object.modifier_apply(modifier=mod.name)


def _decimate_if_needed(obj, target_tris: int) -> None:
    import bpy

    tris = len(obj.data.polygons)
    if tris <= target_tris or tris < 100:
        return
    ratio = max(0.15, min(1.0, target_tris / tris))
    mod = obj.modifiers.new("Decimate", "DECIMATE")
    mod.ratio = ratio
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod.name)


def _apply_face_material(head, texture: Path, normal: Path | None, normal_strength: float = 0.35) -> None:
    import bpy

    mat = bpy.data.materials.new("FaceMat")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    if texture.exists():
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(texture))
        links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])

    if normal and normal.exists():
        ntex = nodes.new("ShaderNodeTexImage")
        ntex.image = bpy.data.images.load(str(normal))
        ntex.image.colorspace_settings.name = "Non-Color"
        nnormal = nodes.new("ShaderNodeNormalMap")
        nnormal.inputs["Strength"].default_value = normal_strength
        links.new(ntex.outputs["Color"], nnormal.inputs["Color"])
        links.new(nnormal.outputs["Normal"], bsdf.inputs["Normal"])

    if "Roughness" in bsdf.inputs:
        bsdf.inputs["Roughness"].default_value = 0.4
    if "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = 0.1

    head.data.materials.clear()
    head.data.materials.append(mat)
    mat.use_backface_culling = False


def _add_eyes_from_meta(head, meta: dict | None) -> list:
    import bpy

    created = []
    if not meta:
        return created

    eye_l = meta.get("eye_left")
    eye_r = meta.get("eye_right")
    radius = float(meta.get("eye_radius") or 0.011)
    if not eye_l or not eye_r:
        return created

    mat = bpy.data.materials.new("EyeMat")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.05, 0.06, 0.08, 1.0)

    for side, pos in (("L", eye_l), ("R", eye_r)):
        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=16,
            ring_count=12,
            radius=radius * 0.75,
            location=(0.0, 0.0, 0.0),
        )
        eye = bpy.context.active_object
        eye.name = f"Eye_{side}"
        eye.data.materials.append(mat)
        eye.parent = head
        eye.location = (float(pos[0]), float(pos[1]), float(pos[2]))
        created.append(eye)
    return created


def _add_neck_local(head, skin_rgb: list[float] | None) -> None:
    import bpy

    verts = _local_bounds(head)
    ys = [v.y for v in verts]
    xs = [v.x for v in verts]
    min_y = min(ys)
    cx = sum(v.x for v in verts) / len(verts)
    cz = sum(v.z for v in verts) / len(verts)
    w = max(xs) - min(xs)
    radius = max(w * 0.15, 0.024)
    depth = 0.065
    rgb = skin_rgb or [0.78, 0.65, 0.58]

    local = __import__("mathutils").Vector((cx, min_y - depth * 0.5 - 0.006, cz))
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=28,
        radius=radius,
        depth=depth,
        location=(0.0, 0.0, 0.0),
    )
    neck = bpy.context.active_object
    neck.name = "Neck"
    mat = bpy.data.materials.new("NeckMat")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
    neck.data.materials.append(mat)
    neck.parent = head
    neck.location = (local.x, local.y, local.z)
    bpy.ops.object.shade_smooth()


def _add_shape_keys(face) -> None:
    import bpy

    if face.data.shape_keys is None:
        face.shape_key_add(name="Basis")

    ys = [v.co.y for v in face.data.vertices]
    y_mid = sum(ys) / max(len(ys), 1)
    y_max = max(ys) if ys else y_mid

    sk_jaw = face.shape_key_add(name="jaw_open")
    for v in sk_jaw.data:
        if v.co.y < y_mid:
            v.co.y -= 0.012
            v.co.z -= 0.005

    sk_blink = face.shape_key_add(name="blink")
    for v in sk_blink.data:
        if v.co.y > y_max * 0.78 and abs(v.co.x) < 0.11:
            v.co.y -= 0.008
            v.co.z -= 0.003


def _append_rig_template():
    import bpy

    if not RIG_BLEND.exists():
        return None, None

    with bpy.data.libraries.load(str(RIG_BLEND), link=False) as (data_from, data_to):
        names = [n for n in data_from.objects if n in ("HeadTemplate", "AvatarArmature")]
        data_to.objects = names

    template = armature = None
    for obj in data_to.objects:
        if obj is None:
            continue
        bpy.context.collection.objects.link(obj)
        if obj.name == "HeadTemplate":
            template = obj
        elif obj.name == "AvatarArmature":
            armature = obj
    return template, armature


def _transfer_rig_weights(target, template) -> bool:
    import bpy

    if template is None or target is None:
        return False

    mod = target.modifiers.new("WeightTransfer", "DATA_TRANSFER")
    mod.object = template
    mod.use_vert_data = True
    mod.data_types_verts = {"VGROUP_WEIGHTS"}
    mod.vert_mapping = "POLYINTERP_NEAREST"
    mod.mix_mode = "REPLACE"
    mod.mix_factor = 1.0

    bpy.ops.object.select_all(action="DESELECT")
    target.select_set(True)
    bpy.context.view_layer.objects.active = target
    try:
        bpy.ops.object.modifier_apply(modifier=mod.name)
    except Exception:
        if mod.name in target.modifiers:
            target.modifiers.remove(mod)
        return False
    return True


def _parent_to_armature(mesh, armature) -> None:
    import bpy

    mesh.parent = armature
    mod = mesh.modifiers.new("Armature", "ARMATURE")
    mod.object = armature
    mesh.parent_type = "OBJECT"


def _setup_animations(root, armature=None, options: dict | None = None) -> None:
    import bpy

    options = options or {}
    anims = options.get("animations") or ["Idle", "Nod"]
    target = armature if armature else root

    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 60

    if not target.animation_data:
        target.animation_data_create()

    if "Idle" in anims:
        target.rotation_euler = (0, 0, 0)
        target.keyframe_insert("rotation_euler", frame=1)
        target.rotation_euler = (0.02, 0, 0.012)
        target.keyframe_insert("rotation_euler", frame=30)
        target.rotation_euler = (0, 0, -0.012)
        target.keyframe_insert("rotation_euler", frame=60)
        if target.animation_data.action:
            target.animation_data.action.name = "Idle"

    if "Nod" in anims:
        nod = bpy.data.actions.new("Nod")
        saved = target.animation_data.action
        target.animation_data.action = nod
        target.rotation_euler = (0, 0, 0)
        target.keyframe_insert("rotation_euler", frame=1)
        target.rotation_euler = (0.22, 0, 0)
        target.keyframe_insert("rotation_euler", frame=12)
        target.rotation_euler = (0, 0, 0)
        target.keyframe_insert("rotation_euler", frame=24)
        track = target.animation_data.nla_tracks.new()
        track.strips.new("Nod", 1, nod)
        target.animation_data.action = saved


def _center_and_scale_mesh(head, target_height: float = 0.26) -> None:
    import bpy

    bbox = _mesh_bounds(head)
    ys = [v.y for v in bbox]
    height = max(ys) - min(ys) if ys else 0.22
    if height > 1e-6:
        factor = target_height / height
        head.scale = (factor, factor, factor)
        bpy.context.view_layer.update()

    bbox = _mesh_bounds(head)
    cx = sum(v.x for v in bbox) / len(bbox)
    cy = sum(v.y for v in bbox) / len(bbox)
    cz = sum(v.z for v in bbox) / len(bbox)
    head.location = (-cx, -cy, -cz)
    bpy.context.view_layer.objects.active = head
    head.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=True)


def _normalize_head(head, pipeline: str, emoca_meta_path: Path | None = None) -> None:
    """Normalize orientation/scale to head_v1 contract."""
    import bpy

    # EMOCA may come in different up/forward conventions.
    if pipeline == "photo_head_emoca" and emoca_meta_path and emoca_meta_path.exists():
        try:
            meta = json.loads(emoca_meta_path.read_text(encoding="utf-8"))
            coord = str(meta.get("coordinate_system", "")).upper()
            if coord.startswith("Z_UP"):
                head.rotation_euler = (-1.5708, 0.0, 0.0)
                bpy.context.view_layer.objects.active = head
                head.select_set(True)
                bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
        except Exception:
            pass
    _center_and_scale_mesh(head)


def _align_template_to_head(template, head) -> None:
    import bpy

    hb = _mesh_bounds(head)
    tb = _mesh_bounds(template)
    h_h = max(v.y for v in hb) - min(v.y for v in hb)
    t_h = max(v.y for v in tb) - min(v.y for v in tb)
    if t_h < 1e-6 or h_h < 1e-6:
        return
    factor = h_h / t_h
    template.scale = (factor, factor, factor)
    bpy.context.view_layer.update()

    hb = _mesh_bounds(head)
    tb = _mesh_bounds(template)
    h_c = (
        sum(v.x for v in hb) / len(hb),
        sum(v.y for v in hb) / len(hb),
        sum(v.z for v in hb) / len(hb),
    )
    t_c = (
        sum(v.x for v in tb) / len(tb),
        sum(v.y for v in tb) / len(tb),
        sum(v.z for v in tb) / len(tb),
    )
    template.location = (h_c[0] - t_c[0], h_c[1] - t_c[1], h_c[2] - t_c[2])
    bpy.context.view_layer.update()
    bpy.context.view_layer.objects.active = template
    template.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=True)


def main() -> None:
    argv = sys.argv
    if "--" not in argv:
        raise SystemExit("usage: blender -b -P run_head_pipeline.py -- job.json")
    job = json.loads(Path(argv[argv.index("--") + 1]).read_text(encoding="utf-8"))

    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"

    mesh_path = job.get("mesh_path")
    if not mesh_path or not Path(mesh_path).resolve().exists():
        raise SystemExit("mesh_path missing")

    pipeline = job.get("pipeline", "photo_head_bust")
    options = job.get("options") or {}
    landmarks_meta = job.get("landmarks_meta") or {}
    emoca_meta_path = Path(job["emoca_meta_path"]).resolve() if job.get("emoca_meta_path") else None
    texture_path = Path(job.get("texture_path") or job["sources"]["front"]).resolve()
    normal_path = Path(job["normal_path"]).resolve() if job.get("normal_path") else None
    out_dir = Path(job["output_dir"]).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    use_rig = pipeline == "photo_head_emoca" and options.get("use_rig_transfer", True)
    template = armature = None
    if use_rig:
        template, armature = _append_rig_template()

    head = _import_mesh(Path(mesh_path).resolve())
    head.name = "Head"
    _clean_mesh(head)
    if pipeline in ("photo_head_landmark", "photo_head_bust"):
        _fill_boundary_holes(head)
        _solidify_face(head, thickness=0.005)
        _clean_mesh(head)

    target_tris = int(options.get("target_tris") or 18000)
    _decimate_if_needed(head, target_tris)
    _normalize_head(head, pipeline, emoca_meta_path)

    rigged = False
    if use_rig and template and armature:
        _align_template_to_head(template, head)
        rigged = _transfer_rig_weights(head, template)
        if rigged:
            bpy.data.objects.remove(template, do_unlink=True)

    use_normal = pipeline == "photo_head_emoca"
    _apply_face_material(
        head,
        texture_path,
        normal_path if use_normal else None,
        normal_strength=0.35,
    )

    morphs = options.get("morphs") or ["jaw_open", "blink"]
    if morphs:
        _add_shape_keys(head)

    if options.get("add_eyes", False):
        _add_eyes_from_meta(head, landmarks_meta)

    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(0, 0, 0))
    root = bpy.context.active_object
    root.name = "AvatarRoot"
    head.parent = root

    if options.get("include_neck", False) and not rigged:
        _add_neck_local(head, landmarks_meta.get("skin_rgb"))

    if rigged and armature:
        armature.parent = root
        _parent_to_armature(head, armature)

    _setup_animations(root, armature if rigged else None, options)

    bpy.ops.object.light_add(type="AREA", location=(0.15, 0.25, 0.45))
    key = bpy.context.active_object
    key.data.energy = 180
    bpy.ops.object.light_add(type="AREA", location=(-0.35, 0.05, 0.25))
    fill = bpy.context.active_object
    fill.data.energy = 60

    head_glb = out_dir / "head.glb"
    bpy.ops.wm.save_as_mainfile(filepath=str(out_dir / "head.blend"))
    bpy.ops.export_scene.gltf(
        filepath=str(head_glb),
        export_format="GLB",
        export_animations=True,
        export_apply=True,
        export_morph=True,
        export_skins=rigged,
    )

    bpy.ops.object.camera_add(location=(0.0, 0.0, 0.5))
    cam = bpy.context.active_object
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 0.3
    scene.camera = cam
    scene.render.filepath = str(out_dir / "thumb.png")
    scene.render.resolution_x = 512
    scene.render.resolution_y = 512
    bpy.ops.render.render(write_still=True)

    print(f"HEAD_OK {head_glb}")


if __name__ == "__main__":
    main()
