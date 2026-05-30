"""Resolve hair asset paths from assets/head/hair/."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HAIR_DIR = ROOT / "assets" / "head" / "hair"
MANIFEST = HAIR_DIR / "manifest.json"


def resolve_hair_asset_path(asset_id: str | None = None) -> Path | None:
    """Return path to hair GLB if present."""
    if not MANIFEST.exists():
        return None
    try:
        data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    except Exception:
        data = {}
    skip = {"", "none", "procedural"}
    default_id = asset_id if asset_id is not None else data.get("default")
    if default_id in {"cap", "procedural"}:
        default_id = data.get("default")
    if not default_id or default_id in skip:
        return None
    assets = data.get("assets") or {}
    entry = assets.get(default_id) if isinstance(assets, dict) else None
    filename = (entry or {}).get("file") if isinstance(entry, dict) else f"{default_id}.glb"
    if not filename:
        return None
    path = HAIR_DIR / filename
    return path if path.is_file() else None
