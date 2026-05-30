"""Validate head rig template basic integrity."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _runner(blend_path: Path) -> dict:
    script = f"""
import bpy, json
from pathlib import Path

blend = r"{blend_path}"
bpy.ops.wm.open_mainfile(filepath=blend)

objs = {{o.name: o for o in bpy.data.objects}}
arm = objs.get("AvatarArmature")
head = objs.get("HeadTemplate")
actions = [a.name for a in bpy.data.actions]
shape_keys = []
if head and head.type == "MESH" and head.data.shape_keys:
    shape_keys = [k.name for k in head.data.shape_keys.key_blocks]
bones = []
if arm and arm.type == "ARMATURE":
    bones = [b.name for b in arm.data.bones]

payload = {{
    "ok": True,
    "has_armature": arm is not None,
    "has_template_head": head is not None,
    "bones": bones,
    "shape_keys": shape_keys,
    "actions": actions,
}}
print(json.dumps(payload, ensure_ascii=False))
"""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tf:
        tf.write(script)
        tmp = Path(tf.name)

    try:
        from api.config import settings

        proc = subprocess.run(
            [settings.resolved_blender_bin, "-b", "-P", str(tmp)],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=90,
        )
    finally:
        tmp.unlink(missing_ok=True)

    out = (proc.stdout or "").splitlines()
    for line in reversed(out):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            return json.loads(line)
    raise RuntimeError((proc.stderr or proc.stdout or "validate failed")[-600:])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--blend",
        default="assets/head/rig_templates/head_rig_v1.blend",
        help="Rig template blend path",
    )
    args = parser.parse_args()

    blend = Path(args.blend).resolve()
    if not blend.exists():
        print(json.dumps({"ok": False, "error": f"missing blend: {blend}"}))
        return 2

    payload = _runner(blend)
    required_bones = {"Root", "Neck", "Head"}
    required_shapes = {"Basis", "jaw_open", "blink"}
    required_actions = {"Idle", "Nod"}

    bones = set(payload.get("bones") or [])
    shapes = set(payload.get("shape_keys") or [])
    actions = set(payload.get("actions") or [])

    missing = {
        "bones": sorted(required_bones - bones),
        "shape_keys": sorted(required_shapes - shapes),
        "actions": sorted(required_actions - actions),
    }
    payload["missing"] = missing
    payload["ok"] = (
        payload.get("has_armature")
        and payload.get("has_template_head")
        and not missing["bones"]
        and not missing["shape_keys"]
        and not missing["actions"]
    )
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if payload["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
