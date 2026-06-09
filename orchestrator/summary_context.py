"""Build rich scene context for enrich / LLM."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_scene_summary_from_disk(work_root: Path, session_id: str, version: int) -> dict[str, Any] | None:
    path = work_root / "sessions" / session_id / f"v{version}" / "scene.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def enrich_scene_summary(
    stored: dict[str, Any] | None,
    *,
    session_id: str,
    version: int,
    work_root: Path | None = None,
) -> dict[str, Any] | None:
    """Merge session store summary with on-disk scene.json (source of truth)."""
    disk: dict[str, Any] | None = None
    if work_root and version >= 1:
        disk = load_scene_summary_from_disk(work_root, session_id, version)

    if disk and stored:
        inv = dict(disk.get("inventory") or {})
        for k, v in (stored.get("inventory") or {}).items():
            inv[k] = inv.get(k, 0) + int(v)
        return {
            **stored,
            **disk,
            "session_id": session_id,
            "version": version,
            "inventory": inv,
            "species": disk.get("species") or stored.get("species", []),
            "kinds": disk.get("kinds") or stored.get("kinds", []),
        }
    return disk or stored


def format_scene_context(summary: dict[str, Any] | None) -> str:
    if not summary:
        return "（无上一版摘要，请仅输出增量 spawn/remove/update 操作）"

    inv = summary.get("inventory") or {}
    inv_parts = [f"{k}×{v}" for k, v in sorted(inv.items()) if v]
    lines = [
        f"版本 v{summary.get('version', '?')}，模式 {summary.get('mode', 'create')}",
        f"环境: {summary.get('environment', 'unknown')}",
        f"小路: {', '.join(summary.get('curve_ids') or []) or '无'}",
        f"已有物体: {', '.join(inv_parts) if inv_parts else '（空）'}",
        f"对象总数约: {summary.get('object_count', '?')}",
        f"三角面约: {summary.get('triangle_count', '?')}",
    ]
    locked = summary.get("locked_ids") or []
    if locked:
        lines.append(f"不可删除(locked): {', '.join(locked[:12])}")

    recent = summary.get("operations") or []
    if recent:
        tail = recent[-8:]
        lines.append("最近操作: " + ", ".join(_op_label(o) for o in tail))

    lines.append(
        "enrich 规则: 只输出增量；勿重复 add_environment/add_curve/set_camera，"
        "除非用户明确要求改天气/地面；用 spawn_* 添加、remove 删除、update_environment 改环境。"
    )
    return "\n".join(lines)


def _op_label(op: dict[str, Any]) -> str:
    kind = op.get("op", "?")
    if kind == "spawn_flower":
        return f"花:{op.get('species')}"
    if kind == "spawn_prop":
        return f"物:{op.get('kind')}"
    if kind == "remove":
        return f"删:{op.get('filter') or op.get('id')}"
    if kind == "update_environment":
        return f"环境→{op.get('preset')}"
    return kind
