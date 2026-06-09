"""根据用户描述生成 stub Scene DSL（无 LLM 时的智能占位）。"""

from __future__ import annotations

import re
from typing import Any

from orchestrator.enums import SPECIES
from orchestrator.mapping import (
    guess_camera,
    guess_environment,
    guess_flower,
    guess_theme,
    has_flower_keyword,
)


def build_stub_operations(prompt: str, scene_summary: dict[str, Any] | None) -> list[dict[str, Any]]:
    p = prompt.lower()
    env = guess_environment(prompt)
    ops: list[dict[str, Any]] = [{"op": "add_environment", "preset": env}]

    if scene_summary:
        return ops + _enrich_ops(prompt, p)

    wants_path = any(k in prompt or k in p for k in ("路", "path", "街", "小道", "trail", "walk"))
    if wants_path or guess_theme(p) in ("park", "garden", "forest", "urban", "courtyard"):
        ops.append(
            {
                "op": "add_curve",
                "id": "path_main",
                "preset": "river_bank" if "河" in prompt or "river" in p else "gentle_s_curve",
                "length_m": 28,
            }
        )

    ops.extend(_main_content_ops(prompt, p, has_path=any(o.get("op") == "add_curve" for o in ops)))
    ops.append({"op": "add_animation", "target": "scene/*", "preset": "wind_sway_gentle", "strength": 0.25})
    ops.append({"op": "set_camera", "preset": guess_camera(p)})
    return ops


def _enrich_ops(prompt: str, p: str) -> list[dict[str, Any]]:
    ops: list[dict[str, Any]] = []

    if re.search(r"删|去掉|移除|清除|remove", prompt + p):
        if re.search(r"石|rock|boulder", p):
            ops.append({"op": "remove", "filter": {"kind": "rock"}})
        if re.search(r"凳|椅|bench", p):
            ops.append({"op": "remove", "filter": {"kind": "bench"}})
        if re.search(r"花|blossom|flower", p):
            ops.append({"op": "remove", "filter": {"species": guess_flower(prompt, p)}})

    if re.search(r"雪|冬天|winter|snow", p):
        ops.append({"op": "update_environment", "preset": "winter_snow_soft"})
    elif re.search(r"秋|autumn|落叶", p):
        ops.append({"op": "update_environment", "preset": "autumn_path_warm"})
    elif re.search(r"海滩|沙滩|beach", p):
        ops.append({"op": "update_environment", "preset": "beach_sand"})

    if re.search(r"薰衣草|lavender", p):
        ops.append(_scatter("lavender", flower=True, count=12))
    if re.search(r"玫瑰|rose", p):
        ops.append(_scatter("rose", flower=True, count=10))
    if re.search(r"樱|cherry|blossom", p):
        ops.append(_scatter("cherry_blossom", flower=True, count=10))
    if re.search(r"向日葵|sunflower", p):
        ops.append(_scatter("sunflower", flower=True, count=8))
    if re.search(r"郁金香|tulip", p):
        ops.append(_scatter("tulip", flower=True, count=10))
    if re.search(r"巨岩|boulder", p):
        ops.append(_scatter("boulder", count=4))
    elif re.search(r"石|rock", p):
        ops.append(_scatter("rock", count=6))
    if re.search(r"凳|椅|bench", p):
        ops.append(_scatter("bench", count=4))
    if re.search(r"灯|lamp|路灯", p):
        ops.append(_scatter("street_lamp", count=3))
    if re.search(r"亭|pavilion| gazebo", p):
        ops.append(_scatter("pavilion", count=1))
    if re.search(r"湖|池|pond|水", p):
        ops.append(_scatter("pond", count=1))
    if re.search(r"棕榈|palm", p):
        ops.append(_scatter("palm_tree", count=4))
    elif re.search(r"松|杉|pine", p):
        ops.append(_scatter("pine_tree", count=8))
    elif re.search(r"树|tree", p):
        ops.append(_scatter("broad_tree", count=6))
    if re.search(r"灌木|bush|灌丛", p):
        ops.append(_scatter("bush", count=8))
    if re.search(r"草|grass", p):
        ops.append(_scatter("grass_patch", count=5))
    if re.search(r"围栏|fence", p):
        ops.append(_scatter("fence", count=6))
    if re.search(r"墙|wall", p):
        ops.append(_scatter("low_wall", count=4))
    if re.search(r"建筑|楼|building", p):
        ops.append(_scatter("building_block", count=3))

    if ops:
        return ops
    return [_scatter("bush", count=8)]


def _main_content_ops(prompt: str, p: str, has_path: bool) -> list[dict[str, Any]]:
    theme = guess_theme(p)
    ops: list[dict[str, Any]] = []
    layout_along = (
        {"type": "along_curve", "curve_id": "path_main", "side": "both", "spacing_m": 2.5}
        if has_path
        else None
    )
    layout_scatter = {"type": "scatter", "area_m2": 55}

    if theme == "beach":
        ops.extend(
            [
                _spawn("palm_tree", 5, layout_scatter),
                _spawn("rock", 8, layout_scatter),
                _spawn("grass_patch", 6, layout_scatter),
            ]
        )
    elif theme == "forest":
        ops.extend(
            [
                _spawn("pine_tree", 18, layout_scatter),
                _spawn("broad_tree", 8, layout_scatter),
                _spawn("rock", 6, layout_scatter),
                _spawn("bush", 12, layout_scatter),
            ]
        )
    elif theme == "urban":
        ops.extend(
            [
                _spawn("street_lamp", 6, layout_along or layout_scatter),
                _spawn("bench", 4, layout_along or layout_scatter),
                _spawn("building_block", 2, layout_scatter),
                _spawn("path_marker", 4, layout_along or layout_scatter),
                _spawn("pavilion", 1, layout_scatter),
                _spawn("low_wall", 3, layout_scatter),
                _spawn("broad_tree", 4, layout_scatter),
            ]
        )
    elif theme == "courtyard":
        ops.extend(
            [
                _spawn("pavilion", 1, layout_scatter),
                _spawn("low_wall", 6, layout_scatter),
                _spawn("broad_tree", 3, layout_scatter),
                _spawn("bench", 2, layout_scatter),
                _spawn("pond", 1, layout_scatter),
            ]
        )
    elif theme == "flower" or has_flower_keyword(prompt, p):
        species = guess_flower(prompt, p)
        ops.append(
            _spawn(
                species,
                14,
                layout_along or layout_scatter,
                flower=True,
                variant={"bloom": 0.75, "height_m": [3.0, 4.5]},
            )
        )
        ops.extend(
            [
                _spawn("bush", 6, layout_scatter),
                _spawn("rock", 3, layout_scatter),
            ]
        )
    elif theme == "park":
        ops.extend(
            [
                _spawn("broad_tree", 10, layout_scatter),
                _spawn("bench", 3, layout_along or layout_scatter),
                _spawn("bush", 8, layout_scatter),
                _spawn("rock", 4, layout_scatter),
            ]
        )
        if has_flower_keyword(prompt, p):
            ops.insert(0, _spawn(guess_flower(prompt, p), 8, layout_scatter, flower=True))
    else:
        # 通用户外混合场景
        ops.extend(
            [
                _spawn("broad_tree", 8, layout_scatter),
                _spawn("rock", 5, layout_scatter),
                _spawn("bush", 6, layout_scatter),
                _spawn("bench", 2, layout_scatter),
            ]
        )
        if has_flower_keyword(prompt, p):
            ops.insert(0, _spawn(guess_flower(prompt, p), 10, layout_along or layout_scatter, flower=True))

    return ops


def _spawn(
    kind: str,
    count: int,
    layout: dict,
    *,
    flower: bool = False,
    variant: dict | None = None,
) -> dict[str, Any]:
    if flower or kind in SPECIES:
        op: dict[str, Any] = {
            "op": "spawn_flower",
            "species": kind,
            "count": count,
            "layout": layout,
        }
        if variant:
            op["variant"] = variant
        return op
    try:
        from orchestrator.asset_catalog import has_assets, pick_assets

        if has_assets() and pick_assets(kind=kind, count=1):
            return {"op": "place_asset", "kind": kind, "count": count, "layout": layout}
    except Exception:
        pass
    return {"op": "spawn_prop", "kind": kind, "count": count, "layout": layout}


def _scatter(kind: str, count: int = 8, *, flower: bool = False) -> dict[str, Any]:
    return _spawn(kind, count, {"type": "scatter", "area_m2": 45}, flower=flower)


