"""从自然语言提示推断 DSL 枚举值（物种、物体、环境、主题）。"""

from __future__ import annotations

import re

from orchestrator.enums import ENVIRONMENT_PRESETS, PROP_KINDS, SPECIES


def guess_flower(prompt: str, p: str | None = None) -> str:
    p = p if p is not None else prompt.lower()
    if "薰衣草" in prompt or "lavender" in p:
        return "lavender"
    if "玫瑰" in prompt or "rose" in p:
        return "rose"
    if "向日葵" in prompt or "sunflower" in p:
        return "sunflower"
    if "郁金香" in prompt or "tulip" in p:
        return "tulip"
    return "cherry_blossom"


def guess_prop(prompt: str) -> str:
    p = prompt.lower()
    if re.search(r"松|杉|pine", p):
        return "pine_tree"
    if re.search(r"棕榈|palm", p):
        return "palm_tree"
    if re.search(r"巨岩|boulder", p):
        return "boulder"
    if re.search(r"石|rock", p):
        return "rock"
    if re.search(r"凳|椅|bench", p):
        return "bench"
    if re.search(r"灯|lamp|路灯", p):
        return "street_lamp"
    if re.search(r"亭|pavilion|gazebo", p):
        return "pavilion"
    if re.search(r"湖|池|pond|water", p):
        return "pond"
    if re.search(r"建筑|楼|building", p):
        return "building_block"
    if re.search(r"路标|marker", p):
        return "path_marker"
    if re.search(r"树|tree", p):
        return "broad_tree"
    return "bush"


def guess_environment(prompt: str) -> str:
    p = prompt.lower()
    if re.search(r"海滩|沙滩|beach", p):
        return "beach_sand"
    if re.search(r"森林|树林|forest", p):
        return "forest_floor"
    if re.search(r"城市|街道|广场|urban|street", p):
        return "urban_plaza"
    if re.search(r"庭院|courtyard", p):
        return "courtyard_stone"
    if re.search(r"秋|autumn|落叶", p):
        return "autumn_path_warm"
    if re.search(r"冬|snow|雪", p):
        return "winter_snow_soft"
    if re.search(r"夏|summer", p):
        return "summer_garden_bright"
    return "spring_meadow_overcast"


def guess_theme(p: str) -> str:
    if re.search(r"海滩|沙滩|beach|海岸", p):
        return "beach"
    if re.search(r"森林|树林|forest|wood", p):
        return "forest"
    if re.search(r"城市|街道|广场|urban|street|plaza|city", p):
        return "urban" if re.search(r"城市|街道|urban|street|city", p) else "park"
    if re.search(r"庭院|园林|courtyard|yard", p):
        return "courtyard"
    if has_flower_keyword("", p):
        return "flower"
    return "generic"


def has_flower_keyword(prompt: str, p: str) -> bool:
    return bool(
        re.search(
            r"花|樱花|玫瑰|薰衣草|向日葵|郁金香|flower|blossom|rose|lavender|tulip|sunflower",
            prompt + p,
        )
    )


def guess_camera(p: str) -> str:
    if re.search(r"森林|forest", p):
        return "forest_clearing"
    if re.search(r"城市|urban|street", p):
        return "urban_corner"
    return "path_overview"


def clamp_species(species: str, prompt: str = "") -> str:
    if species in SPECIES:
        return species
    return guess_flower(prompt, prompt.lower()) if prompt else "cherry_blossom"


def clamp_prop_kind(kind: str, prompt: str = "") -> str:
    if kind in PROP_KINDS:
        return kind
    return guess_prop(prompt) if prompt else "bush"


def clamp_environment(preset: str | None, prompt: str = "") -> str:
    if preset and preset in ENVIRONMENT_PRESETS:
        return preset
    return guess_environment(prompt) if prompt else "spring_meadow_overcast"
