#!/usr/bin/env python3
"""
头发资产生成工具 - 在 Blender 中运行此脚本生成高质量头发资产
使用方法：
blender --background --python generate_hair_assets.py
"""

import bpy
import bmesh
import sys
from pathlib import Path

# 设置输出目录
OUTPUT_DIR = Path(__file__).parent.parent / "assets" / "hair"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def clear_scene():
    """清除场景中的所有物体"""
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()
    
    # 清除数据块
    for block in bpy.data.meshes:
        bpy.data.meshes.remove(block)
    for block in bpy.data.materials:
        bpy.data.materials.remove(block)
    for block in bpy.data.collections:
        bpy.data.collections.remove(block)


def create_hair_long_01():
    """创建长发款式1 - 优雅长发"""
    print("Creating long hair style 01...")
    
    hair_objects = []
    
    # 主头发体积
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=36, radius=0.13, location=(0, 0, 0))
    main_hair = bpy.context.active_object
    main_hair.name = "LongHairMain"
    main_hair.scale = (1.28, 1.18, 2.1)
    
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    
    # 编辑造型
    bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.from_edit_mesh(main_hair.data)
    
    # 删除下半部分
    delete_faces = []
    for face in bm.faces:
        face_center = face.calc_center_median()
        if face_center[2] < -0.06:
            delete_faces.append(face)
    
    if delete_faces:
        bmesh.ops.delete(bm, geom=delete_faces, context='FACES')
    
    # 造型：长发向下延伸
    for v in bm.verts:
        if v.co[1] < -0.05:
            v.co[2] *= 1.4
            v.co[1] *= 1.6
        elif v.co[1] > 0.05:
            v.co[2] *= 1.2
            v.co[1] *= 1.3
    
    bmesh.update_edit_mesh(main_hair.data)
    bpy.ops.object.mode_set(mode='OBJECT')
    
    hair_objects.append(main_hair)
    
    # 头顶蓬起
    bpy.ops.mesh.primitive_uv_sphere_add(segments=28, ring_count=24, radius=0.09, location=(0, 0, 0.12))
    top_hair = bpy.context.active_object
    top_hair.name = "LongHairTop"
    top_hair.scale = (1.2, 1.1, 1.35)
    
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    
    bpy.ops.object.mode_set(mode='EDIT')
    bm_top = bmesh.from_edit_mesh(top_hair.data)
    
    delete_faces_top = []
    for face in bm_top.faces:
        face_center = face.calc_center_median()
        if face_center[2] < 0.06:
            delete_faces_top.append(face)
    
    if delete_faces_top:
        bmesh.ops.delete(bm_top, geom=delete_faces_top, context='FACES')
    
    bmesh.update_edit_mesh(top_hair.data)
    bpy.ops.object.mode_set(mode='OBJECT')
    
    hair_objects.append(top_hair)
    
    # 刘海
    bpy.ops.mesh.primitive_cube_add(size=0.12, location=(0.06, 0, 0.02))
    bangs_hair = bpy.context.active_object
    bangs_hair.name = "LongHairBangs"
    bangs_hair.scale = (1.5, 1.3, 0.45)
    
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    
    bpy.ops.object.mode_set(mode='EDIT')
    bm_bangs = bmesh.from_edit_mesh(bangs_hair.data)
    
    for v in bm_bangs.verts:
        if v.co[0] > 0:
            v.co[2] *= 1.0 + (v.co[0] / 0.06) * 0.5
    
    bmesh.update_edit_mesh(bangs_hair.data)
    bpy.ops.object.mode_set(mode='OBJECT')
    
    hair_objects.append(bangs_hair)
    
    # 合并
    bpy.ops.object.select_all(action='DESELECT')
    for obj in hair_objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = main_hair
    bpy.ops.object.join()
    
    final_hair = bpy.context.active_object
    final_hair.name = "hair_long_01"
    
    return final_hair


def create_hair_short_01():
    """创建短发款式1 - 清爽短发"""
    print("Creating short hair style 01...")
    
    hair_objects = []
    
    # 主头发
    bpy.ops.mesh.primitive_uv_sphere_add(segments=40, ring_count=32, radius=0.12, location=(0, 0, 0.02))
    main_hair = bpy.context.active_object
    main_hair.name = "ShortHairMain"
    main_hair.scale = (1.22, 1.12, 1.15)
    
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    
    bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.from_edit_mesh(main_hair.data)
    
    delete_faces = []
    for face in bm.faces:
        face_center = face.calc_center_median()
        if face_center[2] < -0.05:
            delete_faces.append(face)
    
    if delete_faces:
        bmesh.ops.delete(bm, geom=delete_faces, context='FACES')
    
    bmesh.update_edit_mesh(main_hair.data)
    bpy.ops.object.mode_set(mode='OBJECT')
    
    hair_objects.append(main_hair)
    
    # 头顶
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=20, radius=0.08, location=(0, 0, 0.1))
    top_hair = bpy.context.active_object
    top_hair.name = "ShortHairTop"
    top_hair.scale = (1.15, 1.1, 1.15)
    
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    
    bpy.ops.object.mode_set(mode='EDIT')
    bm_top = bmesh.from_edit_mesh(top_hair.data)
    
    delete_faces_top = []
    for face in bm_top.faces:
        face_center = face.calc_center_median()
        if face_center[2] < 0.05:
            delete_faces_top.append(face)
    
    if delete_faces_top:
        bmesh.ops.delete(bm_top, geom=delete_faces_top, context='FACES')
    
    bmesh.update_edit_mesh(top_hair.data)
    bpy.ops.object.mode_set(mode='OBJECT')
    
    hair_objects.append(top_hair)
    
    # 合并
    bpy.ops.object.select_all(action='DESELECT')
    for obj in hair_objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = main_hair
    bpy.ops.object.join()
    
    final_hair = bpy.context.active_object
    final_hair.name = "hair_short_01"
    
    return final_hair


def create_hair_bob_01():
    """创建波波头款式1 - 优雅波波头"""
    print("Creating bob hair style 01...")
    
    hair_objects = []
    
    # 主头发
    bpy.ops.mesh.primitive_uv_sphere_add(segments=44, ring_count=34, radius=0.125, location=(0, 0, 0))
    main_hair = bpy.context.active_object
    main_hair.name = "BobHairMain"
    main_hair.scale = (1.25, 1.2, 1.5)
    
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    
    bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.from_edit_mesh(main_hair.data)
    
    delete_faces = []
    for face in bm.faces:
        face_center = face.calc_center_median()
        if face_center[2] < -0.06:
            delete_faces.append(face)
    
    if delete_faces:
        bmesh.ops.delete(bm, geom=delete_faces, context='FACES')
    
    # 波波头造型
    for v in bm.verts:
        if v.co[1] < -0.03:
            v.co[1] *= 1.4
        elif v.co[1] > 0.03:
            v.co[1] *= 1.4
    
    bmesh.update_edit_mesh(main_hair.data)
    bpy.ops.object.mode_set(mode='OBJECT')
    
    hair_objects.append(main_hair)
    
    # 刘海
    bpy.ops.mesh.primitive_cube_add(size=0.11, location=(0.05, 0, 0.03))
    bangs_hair = bpy.context.active_object
    bangs_hair.name = "BobHairBangs"
    bangs_hair.scale = (1.6, 1.4, 0.5)
    
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    
    bpy.ops.object.mode_set(mode='EDIT')
    bm_bangs = bmesh.from_edit_mesh(bangs_hair.data)
    
    for v in bm_bangs.verts:
        if v.co[0] > 0:
            v.co[2] *= 1.0 + (v.co[0] / 0.055) * 0.45
    
    bmesh.update_edit_mesh(bangs_hair.data)
    bpy.ops.object.mode_set(mode='OBJECT')
    
    hair_objects.append(bangs_hair)
    
    # 合并
    bpy.ops.object.select_all(action='DESELECT')
    for obj in hair_objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = main_hair
    bpy.ops.object.join()
    
    final_hair = bpy.context.active_object
    final_hair.name = "hair_bob_01"
    
    return final_hair


def export_hair_object(obj, filepath):
    """导出头发对象为 GLB"""
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    
    bpy.ops.export_scene.gltf(
        filepath=str(filepath),
        export_format='GLB',
        use_selection=True,
        export_apply=True,
        export_animations=False,
        export_materials='NONE'
    )
    print(f"Exported: {filepath}")


def main():
    """主函数 - 生成头发资产"""
    print("=" * 50)
    print("Hair Asset Generator")
    print("=" * 50)
    
    clear_scene()
    
    # 生成所有头发款式
    hair_creators = [
        ("hair_long_01", create_hair_long_01),
        ("hair_short_01", create_hair_short_01),
        ("hair_bob_01", create_hair_bob_01),
    ]
    
    generated_assets = []
    
    for asset_name, creator_func in hair_creators:
        try:
            clear_scene()
            hair_obj = creator_func()
            export_path = OUTPUT_DIR / f"{asset_name}.glb"
            export_hair_object(hair_obj, export_path)
            generated_assets.append(asset_name)
            print(f"✓ {asset_name} created successfully!")
        except Exception as e:
            print(f"✗ Failed to create {asset_name}: {e}")
            import traceback
            traceback.print_exc()
    
    print("\n" + "=" * 50)
    print(f"Generated {len(generated_assets)} hair assets:")
    for asset in generated_assets:
        print(f"  - {asset}")
    print(f"Saved to: {OUTPUT_DIR}")
    print("=" * 50)
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
