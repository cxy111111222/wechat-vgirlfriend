"""Head orientation + glTF-safe materials (per-face slots, no procedural nodes)."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Sequence


def detect_face_forward(head) -> tuple[float, float, float]:
    """Unit vector pointing toward the face (camera / -Y contract target)."""
    import numpy as np

    coords = np.array([[v.co.x, v.co.y, v.co.z] for v in head.data.vertices], dtype=np.float64)
    if len(coords) < 20:
        return (0.0, -1.0, 0.0)
    center = coords.mean(axis=0)
    best = (0.0, -1.0, 0.0)
    best_ext = -1.0
    for axis in range(3):
        for sign in (-1.0, 1.0):
            proj = (coords[:, axis] - center[axis]) * sign
            ext = float(np.percentile(proj, 97))
            if ext > best_ext:
                best_ext = ext
                v = [0.0, 0.0, 0.0]
                v[axis] = sign
                best = tuple(v)
    return best


def detect_up_vector(head, forward: Sequence[float]) -> tuple[float, float, float]:
    """Unit vector pointing toward crown, orthogonal to forward."""
    from mathutils import Vector

    import numpy as np

    fwd = Vector(forward).normalized()
    coords = np.array([[v.co.x, v.co.y, v.co.z] for v in head.data.vertices], dtype=np.float64)
    center = coords.mean(axis=0)
    best_up = Vector((0.0, 0.0, 1.0))
    best_ext = -1.0
    for axis in range(3):
        for sign in (-1.0, 1.0):
            cand = Vector([0.0, 0.0, 0.0])
            cand[axis] = sign
            if abs(cand.dot(fwd)) > 0.92:
                continue
            proj = (coords[:, axis] - center[axis]) * sign
            ext = float(np.percentile(proj, 96))
            if ext > best_ext:
                best_ext = ext
                best_up = cand
    up = best_up - fwd * best_up.dot(fwd)
    if up.length < 1e-6:
        up = Vector((0.0, 0.0, 1.0))
    up = up.normalized()

    # Pick sign so chin/front stays below forehead for portrait rendering.
    try:
        fwd_np = np.array([fwd.x, fwd.y, fwd.z], dtype=np.float64)
        up_np = np.array([up.x, up.y, up.z], dtype=np.float64)
        h = coords @ up_np
        fr = coords @ fwd_np
        q_lo = float(np.percentile(h, 20))
        q_hi = float(np.percentile(h, 80))
        lo = fr[h <= q_lo]
        hi = fr[h >= q_hi]
        if len(lo) >= 8 and len(hi) >= 8 and float(lo.mean()) < float(hi.mean()):
            up = -up
    except Exception:
        pass
    return tuple(up.normalized())


def orient_to_studio_contract(head, emoca_meta_path: Path | None = None) -> tuple[float, float, float]:
    """
    Rotate head so face looks toward -Y and crown toward +Z.
    Returns final face-forward vector (should be ~ (0,-1,0)).
    """
    import bpy
    from mathutils import Matrix, Vector

    if emoca_meta_path and emoca_meta_path.exists():
        try:
            import json

            meta = json.loads(emoca_meta_path.read_text(encoding="utf-8"))
            coord = str(meta.get("coordinate_system", "")).upper()
            if coord.startswith("Z_UP"):
                head.rotation_euler = (-math.pi / 2, 0.0, 0.0)
            elif "Z_FORWARD" in coord or coord.startswith("Y_UP"):
                # EMOCA/FLAME: Y-up, face +Z → studio face -Y, crown +Z (rotate +90° about X only).
                head.rotation_euler = (math.pi / 2, 0.0, 0.0)
            bpy.context.view_layer.objects.active = head
            head.select_set(True)
            bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
        except Exception:
            pass

    fwd = Vector(detect_face_forward(head)).normalized()
    target_f = Vector((0.0, -1.0, 0.0))
    if (fwd - target_f).length > 1e-4 and (fwd + target_f).length > 1e-4:
        q1 = fwd.rotation_difference(target_f)
        head.rotation_euler = q1.to_euler()
        bpy.context.view_layer.objects.active = head
        head.select_set(True)
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)

    fwd2 = Vector(detect_face_forward(head)).normalized()
    up = Vector(detect_up_vector(head, fwd2)).normalized()
    target_u = Vector((0.0, 0.0, 1.0))
    up_proj = up - fwd2 * up.dot(fwd2)
    tu_proj = target_u - fwd2 * target_u.dot(fwd2)
    if up_proj.length > 1e-5 and tu_proj.length > 1e-5:
        up_proj.normalize()
        tu_proj.normalize()
        angle = up_proj.angle(tu_proj)
        cross = up_proj.cross(tu_proj)
        if cross.dot(fwd2) < 0:
            angle = -angle
        q2 = Matrix.Rotation(angle, 4, fwd2)
        head.rotation_euler = q2.to_euler()
        bpy.context.view_layer.objects.active = head
        head.select_set(True)
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)

    # Final sanity: ensure detected crown-up points +Z.
    final_f = Vector(detect_face_forward(head)).normalized()
    final_u = Vector(detect_up_vector(head, final_f)).normalized()
    if final_u.dot(target_u) < 0:
        q3 = Matrix.Rotation(math.pi, 4, final_f)
        head.rotation_euler = q3.to_euler()
        bpy.context.view_layer.objects.active = head
        head.select_set(True)
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)

    return detect_face_forward(head)


def sample_skin_rgb(texture: Path, fallback: list[float] | None = None) -> list[float]:
    fb = fallback or [0.78, 0.65, 0.58]
    if not texture.exists():
        return fb
    try:
        from PIL import Image

        with Image.open(texture) as im:
            rgb = im.convert("RGB")
            w, h = rgb.size
            crop = rgb.crop((int(w * 0.28), int(h * 0.35), int(w * 0.72), int(h * 0.72)))
            px = list(crop.resize((32, 32)).getdata())
        if not px:
            return fb
        return [
            sum(p[0] for p in px) / len(px) / 255.0,
            sum(p[1] for p in px) / len(px) / 255.0,
            sum(p[2] for p in px) / len(px) / 255.0,
        ]
    except Exception:
        return fb


def apply_front_photo_uv(
    head,
    *,
    forward: Sequence[float],
    up: Sequence[float] | None = None,
) -> None:
    """Orthographic UV from studio camera — avoids FLAME UV mirroring the face twice."""
    import bpy
    from mathutils import Vector

    mesh = head.data
    fwd = Vector(forward).normalized()
    up_v = Vector(up or (0.0, 0.0, 1.0)).normalized()
    right = fwd.cross(up_v)
    if right.length < 1e-6:
        right = Vector((1.0, 0.0, 0.0))
    else:
        right.normalize()
    up_v = right.cross(fwd).normalized()

    if not mesh.uv_layers:
        mesh.uv_layers.new(name="PhotoUV")
    else:
        mesh.uv_layers.active.name = "PhotoUV"
    uv_data = mesh.uv_layers.active.data

    world_verts = [head.matrix_world @ v.co.copy() for v in mesh.vertices]
    center = sum(world_verts, Vector()) / max(len(world_verts), 1)

    samples_u: list[float] = []
    samples_v: list[float] = []
    for co in world_verts:
        rel = co - center
        if rel.dot(fwd) < -0.01:
            continue
        samples_u.append(rel.dot(right))
        samples_v.append(rel.dot(up_v))

    if len(samples_u) < 8:
        u0, u1, v0, v1 = -0.08, 0.08, -0.1, 0.12
    else:
        margin = 0.06
        u0, u1 = min(samples_u), max(samples_u)
        v0, v1 = min(samples_v), max(samples_v)
        du = max(u1 - u0, 1e-4)
        dv = max(v1 - v0, 1e-4)
        u0 -= du * margin
        u1 += du * margin
        v0 -= dv * margin
        v1 += dv * margin

    du = max(u1 - u0, 1e-4)
    dv = max(v1 - v0, 1e-4)

    for poly in mesh.polygons:
        for loop_i in poly.loop_indices:
            vi = mesh.loops[loop_i].vertex_index
            rel = world_verts[vi] - center
            u = (rel.dot(right) - u0) / du
            v = (rel.dot(up_v) - v0) / dv
            uv_data[loop_i].uv = (max(0.0, min(1.0, u)), 1.0 - max(0.0, min(1.0, v)))


def prune_back_shell(
    head,
    forward: Sequence[float],
    *,
    back_threshold: float = 0.18,
    scalp_threshold: float = 0.62,
    drop_scalp: bool = True,
) -> None:
    """Remove back-facing shell; keep front portrait connected."""
    import bmesh
    from mathutils import Vector

    # `forward` is where the face looks (studio: -Y). Outward front normals oppose it.
    fwd = Vector(forward).normalized()
    up_v = Vector((0.0, 0.0, 1.0))
    right = fwd.cross(up_v)
    if right.length < 1e-6:
        up_v = Vector(detect_up_vector(head, fwd))
        right = fwd.cross(up_v).normalized()
    else:
        right.normalize()
        up_v = right.cross(fwd).normalized()

    mesh = head.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    to_drop = []
    for face in bm.faces:
        n = face.normal.normalized()
        # Normal aligned with face-forward ≈ back of head (away from camera).
        if n.dot(fwd) > back_threshold:
            to_drop.append(face)
        elif drop_scalp and n.dot(up_v) > scalp_threshold:
            to_drop.append(face)
    if to_drop:
        bmesh.ops.delete(bm, geom=to_drop, context="FACES")
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0002)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


def apply_head_material_slots(
    head,
    texture_path: Path,
    landmarks_meta: dict | None,
    *,
    forward: Sequence[float] | None = None,
    frontal_threshold: float = 0.2,
    prune: bool = False,
    drop_scalp: bool = True,
    project_uv: bool = True,
    normal_path: Path | None = None,
) -> None:
    """
    Apply head material. EMOCA path keeps imported UV; bust path may ortho-project the front photo.
    """
    import bpy
    from mathutils import Vector

    fwd = Vector(forward or detect_face_forward(head)).normalized()
    up_v = Vector((0.0, 0.0, 1.0))
    right = fwd.cross(up_v).normalized()
    mesh = head.data
    if project_uv:
        apply_front_photo_uv(head, forward=fwd, up=up_v)
    elif mesh.uv_layers:
        mesh.uv_layers.active = mesh.uv_layers[0]
    else:
        apply_front_photo_uv(head, forward=fwd, up=up_v)

    mat_face = bpy.data.materials.new("HeadFace")
    mat_face.use_nodes = True
    nt = mat_face.node_tree
    nodes, links = nt.nodes, nt.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf_f = nodes.new("ShaderNodeBsdfPrincipled")
    links.new(bsdf_f.outputs["BSDF"], out.inputs["Surface"])
    if texture_path.exists():
        tex = nodes.new("ShaderNodeTexImage")
        img_path = str(texture_path)
        if not project_uv:
            try:
                from PIL import Image
                with Image.open(texture_path) as im:
                    flipped = im.transpose(Image.FLIP_TOP_BOTTOM)
                    flipped_path = str(texture_path.parent / f"{texture_path.stem}_flipped{texture_path.suffix}")
                    flipped.save(flipped_path)
                    img_path = flipped_path
            except Exception:
                pass
        tex.image = bpy.data.images.load(img_path)
        if mesh.uv_layers.active:
            tex_uv = nodes.new("ShaderNodeUVMap")
            tex_uv.uv_map = mesh.uv_layers.active.name
            links.new(tex_uv.outputs["UV"], tex.inputs["Vector"])
        links.new(tex.outputs["Color"], bsdf_f.inputs["Base Color"])
    if normal_path and normal_path.exists():
        ntex = nodes.new("ShaderNodeTexImage")
        ntex.image = bpy.data.images.load(str(normal_path))
        ntex.image.colorspace_settings.name = "Non-Color"
        if mesh.uv_layers.active:
            nuv = nodes.new("ShaderNodeUVMap")
            nuv.uv_map = mesh.uv_layers.active.name
            links.new(nuv.outputs["UV"], ntex.inputs["Vector"])
        nmap = nodes.new("ShaderNodeNormalMap")
        links.new(ntex.outputs["Color"], nmap.inputs["Color"])
        links.new(nmap.outputs["Normal"], bsdf_f.inputs["Normal"])
    if "Roughness" in bsdf_f.inputs:
        bsdf_f.inputs["Roughness"].default_value = 0.44

    mesh.materials.clear()
    mesh.materials.append(mat_face)
    mat_face.use_backface_culling = False

    if prune:
        prune_back_shell(head, fwd, drop_scalp=drop_scalp)
    for poly in mesh.polygons:
        poly.material_index = 0
