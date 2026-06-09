"""
Blender headless entry:
  blender -b empty_scene.blend -P worker/run_scene_dsl.py -- /work/job.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main() -> None:
    argv = sys.argv
    if "--" not in argv:
        raise SystemExit("Usage: blender -b scene.blend -P run_scene_dsl.py -- job.json")

    job_path = Path(argv[argv.index("--") + 1])
    job = json.loads(job_path.read_text(encoding="utf-8"))
    output_dir = Path(job["output_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)

    scene_dsl = job.get("scene_dsl") or {}
    base_blend = job.get("base_blend_path")
    session_id = job.get("session_id", "")
    version = int(job.get("version", 1))

    try:
        import bpy  # type: ignore
    except ImportError:
        _dry_run(output_dir, scene_dsl)
        return

    root = Path(__file__).resolve().parents[1]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    from worker.blender_scene import execute_operations, export_outputs, write_scene_summary

    if base_blend and Path(base_blend).exists():
        bpy.ops.wm.open_mainfile(filepath=str(base_blend))
    else:
        empty = root / "assets" / "empty_scene.blend"
        if empty.exists():
            bpy.ops.wm.open_mainfile(filepath=str(empty))

    assets_root = Path(job["assets_root"]) if job.get("assets_root") else root / "assets"
    exec_summary = execute_operations(bpy, scene_dsl, assets_root=assets_root)
    meta = export_outputs(bpy, output_dir, scene_dsl.get("export", {}), scene_dsl.get("budget"))
    write_scene_summary(output_dir, session_id, version, scene_dsl, exec_summary, meta)

    print(f"Done → {output_dir} ({meta.get('triangle_count', 0)} tris)")


def _dry_run(output_dir: Path, scene_dsl: dict) -> None:
    for name in ("preview.glb", "scene.glb", "scene.blend", "thumb.png", "scene.json"):
        p = output_dir / name
        if name.endswith(".json"):
            p.write_text("{}", encoding="utf-8")
        else:
            p.write_bytes(b"")
    print(f"[dry-run] ops={len(scene_dsl.get('operations', []))}")


if __name__ == "__main__":
    main()
