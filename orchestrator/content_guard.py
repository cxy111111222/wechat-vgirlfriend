"""若 LLM 输出过空，合并 stub 保证场景有足够物体。"""

from __future__ import annotations

from typing import Any

CONTENT_OPS = frozenset({"spawn_flower", "spawn_prop", "place_asset", "add_curve"})


def ensure_rich_content(
    operations: list[dict[str, Any]],
    prompt: str,
    mode: str,
    scene_summary: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    if mode != "create":
        return operations

    content_count = sum(1 for o in operations if o.get("op") in CONTENT_OPS)
    if content_count >= 2:
        return operations

    from orchestrator.scene_planner import build_stub_operations

    stub = build_stub_operations(prompt, scene_summary)
    keep = [o for o in operations if o.get("op") not in CONTENT_OPS]
    fill = [o for o in stub if o.get("op") in CONTENT_OPS]

    if not any(o.get("op") == "add_curve" for o in keep + fill):
        fill = [o for o in stub if o.get("op") == "add_curve"] + fill
    if not any(o.get("op") == "add_animation" for o in keep):
        anim = next((o for o in stub if o.get("op") == "add_animation"), None)
        if anim:
            keep.append(anim)

    merged = keep + fill
    if not any(o.get("op") == "add_environment" for o in merged):
        env = next((o for o in stub if o.get("op") == "add_environment"), None)
        if env:
            merged.insert(0, env)
    if not any(o.get("op") == "set_camera" for o in merged):
        cam = next((o for o in stub if o.get("op") == "set_camera"), None)
        if cam:
            merged.append(cam)

    return merged
