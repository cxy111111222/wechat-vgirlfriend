"""Blender: MediaPipe face mesh → textured bust GLB."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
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
    if not new_objs:
        return bpy.context.active_object

    def _mesh_score(obj) -> tuple[int, float]:
        name = (obj.name or "").lower()
        score = 0
        if "head" in name or "emoca" in name or "face" in name:
            score += 10
        if "sphere" in name or "eye" in name or "teeth" in name:
            score -= 10
        dims = obj.dimensions
        vol = float(max(dims.x, 1e-6) * max(dims.y, 1e-6) * max(dims.z, 1e-6))
        return score, vol

    keep = sorted(new_objs, key=_mesh_score, reverse=True)[0]
    for obj in new_objs:
        if obj is keep:
            continue
        bpy.data.objects.remove(obj, do_unlink=True)
    return keep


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


def _has_boundary_edges(obj) -> bool:
    import bmesh

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    has_boundary = any(e.is_boundary for e in bm.edges)
    bm.free()
    return bool(has_boundary)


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


def _sample_skin_rgb(texture: Path, fallback: list[float] | None = None) -> list[float]:
    from worker.head_export import sample_skin_rgb

    return sample_skin_rgb(texture, fallback)


def _add_hair(
    head,
    texture_path: Path,
    landmarks_meta: dict | None,
    options: dict | None,
    forward: tuple[float, float, float],
    up: tuple[float, float, float],
) -> None:
    from worker.hair_mesh import build_procedural_hair

    print(f"[Hair] _add_hair called, head={head.name}, options={options}")
    print(f"[Hair] Forward vector: {forward}")
    print(f"[Hair] Up vector: {up}")
    
    hair = build_procedural_hair(
        head,
        texture_path,
        landmarks_meta,
        options,
        forward=forward,
        up=up,
    )
    
    if hair:
        print(f"[Hair] Hair added successfully: {hair.name}")
    else:
        print(f"[Hair] Failed to add hair")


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


def _add_shape_keys(
    face,
    *,
    forward: tuple[float, float, float],
    up: tuple[float, float, float] = (0.0, 0.0, 1.0),
) -> None:
    """Morph targets aligned to studio contract: face -Y, crown +Z. Includes lip-sync and facial expressions."""
    import bpy
    from mathutils import Vector

    if face.data.shape_keys is None:
        face.shape_key_add(name="Basis")

    fwd = Vector(forward).normalized()
    up_v = Vector(up).normalized()
    right = fwd.cross(up_v)
    if right.length < 1e-6:
        right = Vector((1.0, 0.0, 0.0))
    else:
        right.normalize()
    up_v = right.cross(fwd).normalized()

    coords = [Vector(v.co) for v in face.data.vertices]
    heights = [c.dot(up_v) for c in coords]
    fronts = [c.dot(fwd) for c in coords]
    sides = [abs(c.dot(right)) for c in coords]
    up_mid = sum(heights) / max(len(heights), 1)
    front_mid = sum(fronts) / max(len(fronts), 1)
    up_max = max(heights) if heights else up_mid

    # Jaw open - for lip-sync (phonemes: AA, OH, EH, etc.)
    sk_jaw = face.shape_key_add(name="jaw_open")
    for i, v in enumerate(sk_jaw.data):
        if heights[i] < up_mid * 0.92 and fronts[i] > front_mid * 0.55:
            v.co += (-up_v * 0.012) + (fwd * 0.006)

    # Blink - eye closure
    sk_blink = face.shape_key_add(name="blink")
    for i, v in enumerate(sk_blink.data):
        if heights[i] > up_max * 0.72 and sides[i] < 0.11:
            v.co += -up_v * 0.008 + fwd * 0.003

    # Mouth smile - happy expression
    sk_smile = face.shape_key_add(name="mouth_smile")
    for i, v in enumerate(sk_smile.data):
        if heights[i] < up_mid * 0.6 and fronts[i] > front_mid * 0.6:
            v.co += up_v * 0.008 - right * (sides[i] * 0.15)

    # Mouth frown - sad/angry expression
    sk_frown = face.shape_key_add(name="mouth_frown")
    for i, v in enumerate(sk_frown.data):
        if heights[i] < up_mid * 0.6 and fronts[i] > front_mid * 0.6:
            v.co += -up_v * 0.006

    # Brow up - surprised/fear expression
    sk_brow_up = face.shape_key_add(name="brow_up")
    brow_region = up_max * 0.85
    for i, v in enumerate(sk_brow_up.data):
        if heights[i] > brow_region and sides[i] < 0.08:
            v.co += up_v * 0.008

    # Brow down - angry/frown expression
    sk_brow_down = face.shape_key_add(name="brow_down")
    for i, v in enumerate(sk_brow_down.data):
        if heights[i] > brow_region * 0.9 and heights[i] < up_max * 0.98 and sides[i] < 0.08:
            v.co += -up_v * 0.006

    # Eye squint - happy/smiling expression
    sk_eye_squint = face.shape_key_add(name="eye_squint")
    for i, v in enumerate(sk_eye_squint.data):
        if heights[i] > up_max * 0.72 and sides[i] < 0.11:
            v.co += -right * 0.004 if coords[i].dot(right) > 0 else right * 0.004

    # Cheek puff - disgust/sad expression
    sk_cheek_puff = face.shape_key_add(name="cheek_puff")
    for i, v in enumerate(sk_cheek_puff.data):
        if heights[i] < up_mid * 0.8 and heights[i] > up_mid * 0.3 and sides[i] > 0.06:
            v.co += right * 0.005 if coords[i].dot(right) > 0 else -right * 0.005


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
    zs = [v.z for v in bbox]
    height = max(zs) - min(zs) if zs else 0.22
    if height < 0.08:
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


def _frame_preview_camera(scene, target_obj) -> None:
    import bpy
    from mathutils import Vector

    pts = []
    for obj in [target_obj, *target_obj.children_recursive]:
        if obj.type != "MESH":
            continue
        if obj.name.startswith("Eye_") or obj.name in ("Jaw", "Neck", "HeadTemplate", "HeadBack"):
            continue
        pts.extend([obj.matrix_world @ v.co for v in obj.data.vertices])
    if not pts:
        return
    center = sum(pts, Vector()) / len(pts)
    min_x = min(p.x for p in pts)
    max_x = max(p.x for p in pts)
    min_z = min(p.z for p in pts)
    max_z = max(p.z for p in pts)
    width = max(max_x - min_x, 0.1)
    height = max(max_z - min_z, 0.1)

    dist = max(width, height) * 1.1
    bpy.ops.object.camera_add(location=(center.x, center.y + dist, center.z))
    cam = bpy.context.active_object
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = max(width, height) * 1.28
    cam.data.clip_start = 0.01
    cam.data.clip_end = 20.0

    # Studio contract: camera on +Y, face toward -Y, up +Z.
    look = center - cam.location
    if look.length > 1e-6:
        cam.rotation_euler = look.to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam


def main() -> None:
    argv = sys.argv
    if "--" not in argv:
        raise SystemExit("usage: blender -b -P run_head_pipeline.py -- job.json")
    job = json.loads(Path(argv[argv.index("--") + 1]).read_text(encoding="utf-8-sig"))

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

    is_emoca = pipeline == "photo_head_emoca"
    head = _import_mesh(Path(mesh_path).resolve())
    head.name = "AvatarHead"
    _clean_mesh(head)
    # EMOCA exports a closed FLAME mesh — solidify distorts the scalp and breaks native UV shading.
    if not is_emoca and _has_boundary_edges(head):
        _fill_boundary_holes(head)
        thickness = float(options.get("face_thickness") or 0.006)
        _solidify_face(head, thickness=thickness)
        _clean_mesh(head)

    # Only decimate bust mesh; keep EMOCA mesh intact for better detail
    if not is_emoca:
        target_tris = int(options.get("target_tris") or 22000)
        _decimate_if_needed(head, target_tris)

    from worker.head_export import apply_head_material_slots, detect_up_vector, orient_to_studio_contract

    face_fwd = orient_to_studio_contract(head, emoca_meta_path)
    _center_and_scale_mesh(head)
    crown_up = detect_up_vector(head, face_fwd)
    try:
        from mathutils import Matrix, Vector

        fwd_v = Vector(face_fwd).normalized()
        up_v = Vector(crown_up).normalized()
        if up_v.dot(Vector((0.0, 0.0, 1.0))) < 0:
            q = Matrix.Rotation(3.141592653589793, 4, fwd_v)
            head.rotation_euler = q.to_euler()
            bpy.context.view_layer.objects.active = head
            head.select_set(True)
            bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
            crown_up = detect_up_vector(head, face_fwd)
    except Exception:
        pass

    rigged = False
    if use_rig and template and armature:
        _align_template_to_head(template, head)
        rigged = _transfer_rig_weights(head, template)
        if rigged:
            bpy.data.objects.remove(template, do_unlink=True)

    use_native_uv = is_emoca or bool(options.get("use_native_uv", False))
    project_uv = bool(options.get("front_only_texture", False)) and not use_native_uv
    apply_head_material_slots(
        head,
        texture_path,
        landmarks_meta,
        forward=face_fwd,
        prune=bool(options.get("prune_back_shell", False)),
        drop_scalp=bool(options.get("include_hair", True)),
        project_uv=project_uv,
        normal_path=normal_path if use_native_uv else None,
    )

    morphs = options.get("morphs") or ["jaw_open", "blink"]
    if morphs:
        _add_shape_keys(head, forward=face_fwd, up=crown_up)

    if options.get("add_eyes", False):
        _add_eyes_from_meta(head, landmarks_meta)

    if options.get("include_hair", True) and not options.get("hair_mask_path"):
        print("[Pipeline] Attempting hair segmentation...")
        try:
            # 先检查 cv2 是否可用
            try:
                import cv2
                print("[Pipeline] OpenCV available, proceeding with segmentation")
            except ImportError:
                print("[Pipeline] OpenCV not available, skipping hair segmentation")
                raise ImportError("OpenCV not available in this environment")
            
            from worker.hair_segment import extract_hair_mask_and_color, detect_hair_style

            texture_path_obj = Path(texture_path) if texture_path else None
            if texture_path_obj and texture_path_obj.exists():
                face_meta_path = out_dir / "face_meta.json"
                seg_result = extract_hair_mask_and_color(texture_path_obj, face_meta_path if face_meta_path.exists() else None)
                if seg_result and seg_result.get("hair_mask_path"):
                    options["hair_mask_path"] = seg_result["hair_mask_path"]
                    if seg_result.get("hair_rgb"):
                        options["hair_color"] = seg_result["hair_rgb"]
                    
                    # 使用标准导入方式
                    import numpy as np
                    from PIL import Image
                    mask = np.array(Image.open(seg_result["hair_mask_path"]).convert("L"))
                    hair_style = detect_hair_style(mask, (512, 512))
                    options["hair_style"] = hair_style
                    print(f"[Pipeline] Hair segmentation complete: mask={options['hair_mask_path']}, style={hair_style}, color={options.get('hair_color')}")
                else:
                    print("[Pipeline] Hair segmentation returned empty result")
            else:
                print(f"[Pipeline] Texture path not found or invalid: {texture_path}")
        except Exception as e:
            print(f"[Pipeline] Hair segmentation skipped due to error: {type(e).__name__}: {e}")

    _add_hair(head, texture_path, landmarks_meta, options, face_fwd, crown_up)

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

    # 导出完整模型
    export_set = {root}
    for obj in root.children_recursive:
        if obj.type != "MESH":
            continue
        if obj.name.startswith("Eye_") or obj.name in ("AvatarHead", "Hair"):
            export_set.add(obj)

    bpy.ops.object.select_all(action="DESELECT")
    for obj in export_set:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = head
    bpy.ops.export_scene.gltf(
        filepath=str(head_glb),
        export_format="GLB",
        export_animations=bool(rigged),
        export_apply=True,
        export_morph=True,
        export_skins=False,
        export_materials="EXPORT",
        use_selection=True,
    )
    
    # 单独导出头发
    hair_glb = out_dir / "hair.glb"
    hair_obj = None
    for obj in root.children_recursive:
        if obj.name == "Hair" or obj.name.startswith("HairParticle"):
            hair_obj = obj
            break

    if hair_obj:
        print(f"[Export] Exporting hair separately to {hair_glb}")
        bpy.ops.object.select_all(action="DESELECT")
        hair_obj.select_set(True)
        bpy.context.view_layer.objects.active = hair_obj
        bpy.ops.export_scene.gltf(
            filepath=str(hair_glb),
            export_format="GLB",
            export_animations=False,
            export_apply=True,
            export_morph=False,
            export_skins=False,
            export_materials="EXPORT",
            use_selection=True,
        )
        print(f"[Export] Hair exported successfully")

    _frame_preview_camera(scene, root)
    scene.render.filepath = str(out_dir / "thumb.png")
    scene.render.resolution_x = 512
    scene.render.resolution_y = 512
    bpy.ops.render.render(write_still=True)

    print(f"HEAD_OK {head_glb}")


if __name__ == "__main__":
    main()
