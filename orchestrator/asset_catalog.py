"""本地资产库 manifest 检索（Poly Haven 同步结果）。"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

from api.config import settings

from orchestrator.asset_kind_map import KIND_TO_TAGS, SPECIES_FLOWER_FALLBACK


def _manifest_path() -> Path:
    return Path(settings.assets_root) / "library" / "manifest.json"


def load_manifest() -> dict[str, Any]:
    path = _manifest_path()
    if not path.exists():
        return {"assets": {}, "tag_index": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def has_assets() -> bool:
    return bool(load_manifest().get("assets"))


def asset_count() -> int:
    return len(load_manifest().get("assets", {}))


def get_asset(asset_id: str) -> dict[str, Any] | None:
    return load_manifest().get("assets", {}).get(asset_id)


def resolve_asset_path(asset_id: str) -> Path | None:
    rec = get_asset(asset_id)
    if not rec:
        return None
    root = Path(settings.assets_root)
    gltf = root / rec["path"] / rec.get("file", "model.gltf")
    return gltf if gltf.exists() else None


def pick_assets(
    *,
    kind: str | None = None,
    tag: str | None = None,
    asset_id: str | None = None,
    count: int = 1,
    rng: random.Random | None = None,
) -> list[str]:
    """按 kind / tag / 显式 id 选取资产 id 列表。"""
    manifest = load_manifest()
    assets: dict[str, Any] = manifest.get("assets", {})
    index: dict[str, list[str]] = manifest.get("tag_index", {})
    if not assets:
        return []

    rng = rng or random.Random()

    if asset_id and asset_id in assets:
        return [asset_id] * min(count, 1)

    candidates: list[str] = []
    if tag:
        candidates = list(index.get(tag.lower(), []))
    if kind and not candidates:
        for t in KIND_TO_TAGS.get(kind, [kind]):
            candidates.extend(index.get(t, []))
        if kind in index:
            candidates.extend(index[kind])
    if not candidates and kind:
        for aid, rec in assets.items():
            if kind in rec.get("kind_hints", []):
                candidates.append(aid)

    candidates = list(dict.fromkeys(candidates))
    if not candidates and kind in (
        "bush", "pine_tree", "broad_tree", "palm_tree", "grass_patch", "rock", "boulder",
    ):
        for fallback in ("plant", "nature", "shrub", "foliage", "floral", "outdoor"):
            candidates.extend(index.get(fallback, []))
        candidates = list(dict.fromkeys(candidates))
    if not candidates and tag and tag in SPECIES_FLOWER_FALLBACK:
        for fallback in SPECIES_FLOWER_FALLBACK[tag]:
            candidates.extend(index.get(fallback, []))
        candidates = list(dict.fromkeys(candidates))
    if not candidates:
        return []

    rng.shuffle(candidates)
    out: list[str] = []
    for i in range(count):
        out.append(candidates[i % len(candidates)])
    return out


def catalog_summary_for_llm(max_items: int = 12) -> str:
    manifest = load_manifest()
    assets = manifest.get("assets", {})
    if not assets:
        return "（本地资产库为空，仍可用 spawn_prop）"
    lines = [f"本地 CC0 资产库 {len(assets)} 个（Poly Haven），可用 place_asset："]
    for aid in list(assets.keys())[:max_items]:
        rec = assets[aid]
        hints = ",".join(rec.get("kind_hints", [])[:4])
        lines.append(f"  - {aid}: {rec.get('name')} [{hints}]")
    if len(assets) > max_items:
        lines.append(f"  … 另有 {len(assets) - max_items} 个")
    return "\n".join(lines)
