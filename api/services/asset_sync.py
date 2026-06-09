"""Poly Haven (CC0) 资产全自动同步 → assets/library/"""

from __future__ import annotations

import json
import logging
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from api.config import settings

logger = logging.getLogger(__name__)

POLYHAVEN_ASSETS_URL = "https://api.polyhaven.com/assets"
POLYHAVEN_INFO_URL = "https://api.polyhaven.com/info/{asset_id}"
POLYHAVEN_FILES_URL = "https://api.polyhaven.com/files/{asset_id}"

# 与户外场景相关的标签/分类（用于筛选）
SCENE_KEYWORDS = frozenset({
    "nature", "outdoor", "plant", "tree", "rock", "stone", "bush", "shrub",
    "garden", "forest", "grass", "flower", "bench", "furniture", "wood",
    "landscaping", "park", "foliage", "leaves", "moss", "dirt", "ground",
    "prop", "exterior", "stump", "planter", "fire", "chair", "table",
})

from orchestrator.asset_kind_map import KIND_TO_TAGS


def library_root() -> Path:
    return Path(settings.assets_root) / "library"


def manifest_path() -> Path:
    return library_root() / "manifest.json"


def _score_asset(meta: dict[str, Any]) -> int:
    tags = {t.lower() for t in meta.get("tags", [])}
    cats = " ".join(meta.get("categories", [])).lower()
    name = (meta.get("name") or "").lower()
    score = 0
    for kw in SCENE_KEYWORDS:
        if kw in tags:
            score += 3
        if kw in cats or kw in name:
            score += 1
    if meta.get("type") == 2:  # models
        score += 1
    return score


def _gltf_1k_package(files_json: dict[str, Any]) -> dict[str, Any] | None:
    gltf_root = files_json.get("gltf") or {}
    entry = gltf_root.get("1k", {}).get("gltf")
    if not entry or not entry.get("url"):
        return None
    total = int(entry.get("size") or 0)
    includes: dict[str, Any] = {}
    for rel, info in (entry.get("include") or {}).items():
        includes[rel] = info
        total += int(info.get("size") or 0)
    return {"url": entry["url"], "includes": includes, "total_bytes": total, "md5": entry.get("md5")}


def _kind_hints(tags: list[str], categories: list[str]) -> list[str]:
    hints: set[str] = set()
    blob = " ".join(tags + categories).lower()
    for kind, kws in KIND_TO_TAGS.items():
        if any(k in blob for k in kws):
            hints.add(kind)
    if any(t in blob for t in ("rock", "stone")):
        hints.add("rock")
    if "shrub" in blob or "bush" in blob:
        hints.add("bush")
    if "tree" in blob or "stump" in blob:
        hints.add("broad_tree")
    if "bench" in blob or "chair" in blob and "outdoor" in blob:
        hints.add("bench")
    return sorted(hints)[:8]


def _diversify_pick(ranked: list[tuple], cap: int) -> list[tuple]:
    """按 kind_hints 轮转选取，避免一次同步全是灌木。"""
    buckets: dict[str, list[tuple]] = {}
    for item in ranked:
        score, poly, aid, meta = item
        tags = meta.get("tags", [])
        cats = meta.get("categories", [])
        hints = _kind_hints([t.lower() for t in tags], cats)
        key = hints[0] if hints else "misc"
        buckets.setdefault(key, []).append(item)

    order = ["rock", "bush", "broad_tree", "bench", "grass_patch", "pine_tree", "misc"]
    out: list[tuple] = []
    idx = 0
    while len(out) < cap and buckets:
        progressed = False
        for k in order:
            if k not in buckets or not buckets[k]:
                continue
            out.append(buckets[k].pop(0))
            progressed = True
            if len(out) >= cap:
                break
        if not progressed:
            rest = [x for b in buckets.values() for x in b]
            out.extend(rest[: cap - len(out)])
            break
        idx += 1
        if idx > cap * 3:
            break
    return out[:cap]


def _build_tag_index(assets: dict[str, Any]) -> dict[str, list[str]]:
    index: dict[str, list[str]] = {}
    for aid, rec in assets.items():
        for tag in rec.get("tags", []):
            index.setdefault(tag.lower(), []).append(aid)
        for hint in rec.get("kind_hints", []):
            index.setdefault(hint, []).append(aid)
    for ids in index.values():
        ids.sort()
    return index


def load_manifest() -> dict[str, Any]:
    path = manifest_path()
    if not path.exists():
        return {"version": 1, "assets": {}, "tag_index": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def manifest_needs_sync() -> bool:
    if not settings.asset_auto_sync:
        return False
    path = manifest_path()
    if not path.exists():
        return True
    try:
        data = load_manifest()
        synced = data.get("synced_at")
        if not synced or not data.get("assets"):
            return True
        ts = datetime.fromisoformat(synced.replace("Z", "+00:00"))
        age_h = (datetime.now(timezone.utc) - ts).total_seconds() / 3600
        return age_h >= settings.asset_sync_interval_hours
    except Exception:
        return True


def _download_file(client: httpx.Client, url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        return
    with client.stream("GET", url, follow_redirects=True, timeout=120.0) as resp:
        resp.raise_for_status()
        dest.write_bytes(resp.read())


def _download_asset_package(
    client: httpx.Client,
    asset_id: str,
    package: dict[str, Any],
    dest_dir: Path,
) -> Path:
    gltf_dest = dest_dir / "model.gltf"
    _download_file(client, package["url"], gltf_dest)
    for rel, info in package["includes"].items():
        rel_path = Path(rel)
        _download_file(client, info["url"], dest_dir / rel_path)
    return gltf_dest


def sync_polyhaven_library(
    *,
    force: bool = False,
    max_assets: int | None = None,
) -> dict[str, Any]:
    """
    从 Poly Haven 拉取符合条件的模型（CC0），写入 assets/library/。
    返回同步统计。
    """
    if not force and not manifest_needs_sync():
        m = load_manifest()
        return {
            "status": "skipped",
            "reason": "within sync interval",
            "asset_count": len(m.get("assets", {})),
        }

    root = library_root()
    root.mkdir(parents=True, exist_ok=True)
    cap = max_assets or settings.asset_sync_max_count
    max_poly = settings.asset_max_polycount
    max_mb = settings.asset_max_package_mb

    stats = {"downloaded": 0, "skipped": 0, "failed": 0, "errors": []}

    with httpx.Client(timeout=60.0) as client:
        catalog = client.get(POLYHAVEN_ASSETS_URL, params={"t": "models"}).json()

        ranked: list[tuple[int, int, str, dict]] = []
        for aid, meta in catalog.items():
            score = _score_asset(meta)
            if score < 2:
                continue
            poly = int(meta.get("polycount") or 0)
            if poly > max_poly:
                stats["skipped"] += 1
                continue
            ranked.append((score, poly, aid, meta))
        ranked.sort(key=lambda x: (-x[0], x[1]))
        selected = _diversify_pick(ranked, cap)

        manifest_assets: dict[str, Any] = {}

        for score, poly, aid, meta in selected:
            try:
                files_json = client.get(POLYHAVEN_FILES_URL.format(asset_id=aid)).json()
                package = _gltf_1k_package(files_json)
                if not package:
                    stats["skipped"] += 1
                    continue
                if package["total_bytes"] > max_mb * 1024 * 1024:
                    stats["skipped"] += 1
                    continue

                info = client.get(POLYHAVEN_INFO_URL.format(asset_id=aid)).json()
                dest_dir = root / aid
                _download_asset_package(client, aid, package, dest_dir)

                tags = [t.lower() for t in info.get("tags", [])]
                categories = info.get("categories", [])
                gltf_rel = "model.gltf"
                seen = len(manifest_assets)
                manifest_assets[aid] = {
                    "asset_id": aid,
                    "name": info.get("name", aid),
                    "source": "polyhaven",
                    "license": "CC0",
                    "source_url": f"https://polyhaven.com/a/{aid}",
                    "tags": tags,
                    "categories": categories,
                    "polycount": poly,
                    "kind_hints": _kind_hints(tags, categories),
                    "file": gltf_rel,
                    "path": str(dest_dir.relative_to(Path(settings.assets_root))).replace("\\", "/"),
                    "thumbnail_url": info.get("thumbnail_url"),
                    "score": score,
                }
                stats["downloaded"] += 1
                logger.info("synced asset %s (%s)", aid, info.get("name"))
                time.sleep(0.15)
            except Exception as exc:
                stats["failed"] += 1
                stats["errors"].append(f"{aid}: {exc}")
                logger.warning("sync failed %s: %s", aid, exc)

    manifest = {
        "version": 1,
        "source": "polyhaven",
        "license": "CC0 — https://polyhaven.com/license",
        "synced_at": datetime.now(timezone.utc).isoformat(),
        "assets": manifest_assets,
        "tag_index": _build_tag_index(manifest_assets),
        "stats": stats,
    }
    manifest_path().write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    stats["status"] = "done"
    stats["asset_count"] = len(manifest_assets)
    return stats


def run_background_sync() -> None:
    """在后台线程触发同步，不阻塞 API 启动。"""
    if not settings.asset_auto_sync:
        return
    import threading

    def _job() -> None:
        try:
            sync_polyhaven_library()
        except Exception as exc:
            logger.exception("background asset sync failed: %s", exc)

    threading.Thread(target=_job, name="asset-sync", daemon=True).start()
