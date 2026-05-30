"""Normalize LLM JSON into Scene DSL operations."""

from __future__ import annotations

import re
from typing import Any

from orchestrator.enums import ENVIRONMENT_PRESETS, OPERATIONS, PROP_KINDS, SPECIES
from orchestrator.mapping import clamp_environment, clamp_prop_kind, clamp_species, guess_environment
from orchestrator.scene_planner import build_stub_operations

# LLM 可能把 type 写成这些别名 → spawn_prop.kind
_PROP_ALIASES: dict[str, str] = {
    "tree": "broad_tree",
    "pine": "pine_tree",
    "palm": "palm_tree",
    "rock": "rock",
    "stone": "rock",
    "boulder": "boulder",
    "bench": "bench",
    "lamp": "street_lamp",
    "street_lamp": "street_lamp",
    "light": "street_lamp",
    "pavilion": "pavilion",
    "gazebo": "pavilion",
    "fence": "fence",
    "bush": "bush",
    "shrub": "bush",
    "grass": "grass_patch",
    "pond": "pond",
    "lake": "pond",
    "water": "pond",
    "wall": "low_wall",
    "building": "building_block",
    "house": "building_block",
    "marker": "path_marker",
}

_FLOWER_ALIASES = {s: s for s in SPECIES}
for cn, en in [
    ("樱花", "cherry_blossom"),
    ("玫瑰", "rose"),
    ("薰衣草", "lavender"),
    ("向日葵", "sunflower"),
    ("郁金香", "tulip"),
]:
    _FLOWER_ALIASES[cn] = en

ENRICH_OPS = frozenset({
    "spawn_flower",
    "spawn_prop",
    "place_asset",
    "add_animation",
    "add_particles",
    "remove",
    "update_environment",
})


def normalize_operations(
    raw_ops: list[Any],
    prompt: str,
    mode: str = "create",
    scene_summary: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    is_enrich = mode == "enrich"
    out: list[dict[str, Any]] = []

    for item in raw_ops:
        if not isinstance(item, dict):
            continue
        normalized = _normalize_one(item, prompt)
        if normalized:
            out.append(normalized)

    if is_enrich:
        out = [o for o in out if o.get("op") in ENRICH_OPS]
        if not any(o.get("op") == "update_environment" for o in out):
            if re.search(r"雪|冬天|winter|snow|秋|autumn|海滩|beach|森林|forest|城市|urban", prompt.lower()):
                preset = guess_environment(prompt)
                if scene_summary and scene_summary.get("environment") != preset:
                    out.insert(0, {"op": "update_environment", "preset": preset})
        if not out:
            return build_stub_operations(prompt, scene_summary)
        return [_prefer_place_asset(o) for o in out]

    if not out:
        return build_stub_operations(prompt, scene_summary)

    env_preset = guess_environment(prompt)
    if not any(o.get("op") == "add_environment" for o in out):
        out.insert(0, {"op": "add_environment", "preset": env_preset})

    needs_curve = any(
        o.get("layout", {}).get("type") == "along_curve"
        for o in out
        if o.get("op") in ("spawn_flower", "spawn_prop", "place_asset")
    )
    if needs_curve and not any(o.get("op") == "add_curve" for o in out):
        out.insert(1, {"op": "add_curve", "id": "path_main", "preset": "gentle_s_curve", "length_m": 24})

    if not any(o.get("op") == "set_camera" for o in out):
        out.append({"op": "set_camera", "preset": "path_overview"})
    return [_prefer_place_asset(o) for o in out]


def _normalize_one(item: dict[str, Any], prompt: str) -> dict[str, Any] | None:
    raw_op = item.get("op") or item.get("type") or item.get("operation")
    if not raw_op:
        return None

    op = str(raw_op).lower()

    if op in ("sky", "environment", "ground", "world", "terrain"):
        return {"op": "add_environment", "preset": _normalize_env_preset(item.get("preset"), prompt)}

    # LLM 常写 spawn_tree / tree / rock → 转为 spawn_prop
    if op in ("spawn_tree", "spawn_rock", "spawn_bench", "spawn_object", "spawn_prop", "place_prop"):
        kind = item.get("kind") or item.get("species") or item.get("object") or op.replace("spawn_", "")
        return _normalize_spawn_prop(kind, item, prompt)

    if op in _PROP_ALIASES or op in PROP_KINDS:
        return _normalize_spawn_prop(op, item, prompt)

    if op in _FLOWER_ALIASES or (op == "flower" and item.get("species")):
        species = item.get("species") or _FLOWER_ALIASES.get(op) or clamp_species("", prompt)
        species = clamp_species(species, prompt)
        return _normalize_spawn_flower(species, item, prompt)

    if op == "spawn_flower":
        species = item.get("species", "cherry_blossom")
        species = clamp_species(species, prompt)
        return _normalize_spawn_flower(species, item, prompt)

    if op not in OPERATIONS:
        return None

    normalized: dict[str, Any] = {"op": op}
    if op == "spawn_prop":
        kind = item.get("kind", "rock")
        return _prefer_place_asset(_normalize_spawn_prop(kind, item, prompt))
    if op == "place_asset":
        return _normalize_place_asset(item, prompt)
    if op in ("add_environment", "update_environment"):
        normalized["op"] = op
        normalized["preset"] = _normalize_env_preset(item.get("preset"), prompt)
    elif op == "remove":
        normalized["op"] = "remove"
        if item.get("id"):
            normalized["id"] = item["id"]
        if item.get("filter"):
            normalized["filter"] = item["filter"]
        elif item.get("species"):
            normalized["filter"] = {"species": item["species"]}
        elif item.get("kind"):
            normalized["filter"] = {"kind": item["kind"]}
        normalized["locked"] = bool(item.get("locked"))
    elif op == "add_curve":
        normalized["id"] = item.get("id", "path_main")
        normalized["preset"] = item.get("preset", "gentle_s_curve")
        normalized["length_m"] = float(item.get("length_m", 24))
    elif op == "add_animation":
        normalized["target"] = item.get("target", "scene/*")
        normalized["preset"] = item.get("preset") or item.get("animation", "wind_sway_gentle")
        normalized["strength"] = float(item.get("strength", item.get("intensity", 0.3)))
    elif op == "set_camera":
        normalized["preset"] = item.get("preset", "path_overview")
    elif op == "add_particles":
        normalized["preset"] = item.get("preset", "petal_fall")
    else:
        for k, v in item.items():
            if k not in ("type", "operation"):
                normalized[k] = v
    return normalized


def _normalize_spawn_flower(species: str, item: dict, prompt: str) -> dict[str, Any]:
    op: dict[str, Any] = {
        "op": "spawn_flower",
        "species": species,
        "count": min(int(item.get("count", 10)), 50),
        "layout": _normalize_layout(item, prompt),
    }
    if item.get("variant"):
        op["variant"] = item["variant"]
    return op


def _normalize_spawn_prop(kind: str, item: dict, prompt: str) -> dict[str, Any]:
    k = str(kind).lower()
    k = _PROP_ALIASES.get(k, k)
    if k in SPECIES:
        return _normalize_spawn_flower(k, item, prompt)
    if k not in PROP_KINDS:
        k = clamp_prop_kind(k, prompt)
    return _prefer_place_asset(
        {
            "op": "spawn_prop",
            "kind": k,
            "count": min(int(item.get("count", 6)), 40),
            "layout": _normalize_layout(item, prompt),
        }
    )


def _normalize_place_asset(item: dict, prompt: str) -> dict[str, Any]:
    op: dict[str, Any] = {
        "op": "place_asset",
        "count": min(int(item.get("count", 6)), 20),
        "layout": _normalize_layout(item, prompt),
    }
    if item.get("asset_id"):
        op["asset_id"] = item["asset_id"]
    if item.get("kind"):
        op["kind"] = clamp_prop_kind(str(item["kind"]), prompt)
    if item.get("tag"):
        op["tag"] = str(item["tag"]).lower()
    if not op.get("asset_id") and not op.get("kind") and not op.get("tag"):
        op["kind"] = clamp_prop_kind("rock", prompt)
    return op


def prefer_place_asset(op: dict[str, Any]) -> dict[str, Any]:
    return _prefer_place_asset(op)


def _prefer_place_asset(op: dict[str, Any]) -> dict[str, Any]:
    if op.get("op") not in ("spawn_prop", "spawn_flower"):
        return op
    try:
        from orchestrator.asset_catalog import has_assets, pick_assets

        if not has_assets():
            return op
        if op.get("op") == "spawn_flower":
            species = op.get("species")
            if species and pick_assets(tag=species, count=1):
                return {
                    "op": "place_asset",
                    "tag": species,
                    "count": op.get("count", 1),
                    "layout": op.get("layout", {"type": "scatter", "area_m2": 40}),
                }
        kind = op.get("kind")
        if kind and pick_assets(kind=kind, count=1):
            return {
                "op": "place_asset",
                "kind": kind,
                "count": op.get("count", 1),
                "layout": op.get("layout", {"type": "scatter", "area_m2": 40}),
            }
        if pick_assets(kind=op.get("kind") or "bush", count=1):
            return {
                "op": "place_asset",
                "kind": op.get("kind") or "bush",
                "count": op.get("count", 1),
                "layout": op.get("layout", {"type": "scatter", "area_m2": 40}),
            }
    except Exception:
        pass
    return op


def _normalize_layout(item: dict, prompt: str) -> dict[str, Any]:
    layout = item.get("layout")
    if isinstance(layout, dict):
        return layout
    dist = str(item.get("distribution", "")).lower()
    if dist in ("row", "line", "path", "along"):
        return {"type": "along_curve", "curve_id": "path_main", "side": "both", "spacing_m": 2.5}
    return {"type": "scatter", "area_m2": float(item.get("area_m2", 45))}


def _normalize_env_preset(preset: str | None, prompt: str) -> str:
    return clamp_environment(preset, prompt)
