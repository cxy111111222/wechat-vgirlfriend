"""Blender 子进程内读取本地资产 manifest（不依赖 api / pydantic）。"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

from orchestrator.asset_kind_map import KIND_TO_TAGS, SPECIES_FLOWER_FALLBACK

DEFAULT_ASSETS_ROOT = Path(__file__).resolve().parents[1] / "assets"
def manifest_path(assets_root: Path | None = None) -> Path:
    root = assets_root or DEFAULT_ASSETS_ROOT
    return root / "library" / "manifest.json"


def load_manifest(assets_root: Path | None = None) -> dict[str, Any]:
    path = manifest_path(assets_root)
    if not path.exists():
        return {"assets": {}, "tag_index": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def has_assets(assets_root: Path | None = None) -> bool:
    return bool(load_manifest(assets_root).get("assets"))


def resolve_asset_path(asset_id: str, assets_root: Path | None = None) -> Path | None:
    manifest = load_manifest(assets_root)
    rec = manifest.get("assets", {}).get(asset_id)
    if not rec:
        return None
    root = assets_root or DEFAULT_ASSETS_ROOT
    gltf = root / rec["path"] / rec.get("file", "model.gltf")
    return gltf if gltf.exists() else None


def pick_assets(
    *,
    assets_root: Path | None = None,
    kind: str | None = None,
    tag: str | None = None,
    asset_id: str | None = None,
    count: int = 1,
    rng: random.Random | None = None,
) -> list[str]:
    manifest = load_manifest(assets_root)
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

    # 无精确匹配时：植物类 kind 回退到任意 plant/nature 资产
    if not candidates and kind in (
        "bush", "pine_tree", "broad_tree", "palm_tree", "grass_patch",
        "rock", "boulder",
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
    return [candidates[i % len(candidates)] for i in range(count)]
