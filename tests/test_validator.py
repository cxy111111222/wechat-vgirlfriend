"""Scene DSL schema validation tests."""

import json
from pathlib import Path

import pytest

from orchestrator.normalize import normalize_operations
from orchestrator.summary_context import format_scene_context
from orchestrator.validator import apply_rules, validate_scene_dsl

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "schema" / "scene_dsl.v1.json"


@pytest.fixture
def sample_dsl():
    return {
        "version": 1,
        "session_id": "8f3c2a1e-7b2d-4e9a-9c1f-2a3b4c5d6e7f",
        "mode": "create",
        "operations": [
            {"op": "add_environment", "preset": "spring_meadow_overcast"},
            {
                "op": "spawn_flower",
                "species": "cherry_blossom",
                "count": 14,
                "layout": {"type": "along_curve", "curve_id": "path_main"},
            },
        ],
        "export": {"glb": {"animations": True, "apply_modifiers": True}},
        "budget": {"max_triangles": 400000},
    }


def test_schema_valid(sample_dsl):
    errors = validate_scene_dsl(sample_dsl, SCHEMA)
    assert errors == []


def test_apply_rules_maps_species_from_prompt(sample_dsl):
    sample_dsl["operations"][1]["species"] = "invalid_flower"
    sample_dsl["operations"][1]["count"] = 999
    fixed = apply_rules(sample_dsl, prompt="薰衣草田")
    op = fixed["operations"][1]
    assert op["species"] == "lavender"
    assert op["count"] == 50


def test_apply_rules_maps_prop_from_prompt():
    dsl = {
        "version": 1,
        "session_id": "8f3c2a1e-7b2d-4e9a-9c1f-2a3b4c5d6e7f",
        "mode": "enrich",
        "operations": [{"op": "spawn_prop", "kind": "unknown_thing", "count": 3, "layout": {"type": "scatter", "area_m2": 20}}],
        "export": {"glb": {"animations": True, "apply_modifiers": True}},
        "budget": {"max_triangles": 400000},
    }
    fixed = apply_rules(dsl, prompt="路边加几棵松树")
    assert fixed["operations"][0]["kind"] == "pine_tree"


def test_enrich_normalize_spawn_only():
    ops = normalize_operations(
        [
            {"op": "add_environment", "preset": "urban_plaza"},
            {"op": "spawn_prop", "kind": "bench", "count": 2, "layout": {"type": "scatter", "area_m2": 30}},
        ],
        "加几张长椅",
        mode="enrich",
        scene_summary={"version": 1, "inventory": {"broad_tree": 5}},
    )
    assert all(o["op"] in ("spawn_flower", "spawn_prop", "remove", "update_environment", "add_animation", "add_particles", "place_asset") for o in ops)
    assert not any(o["op"] == "add_environment" for o in ops)


def test_format_scene_context():
    text = format_scene_context(
        {
            "version": 2,
            "environment": "urban_plaza",
            "inventory": {"bench": 3, "cherry_blossom": 10},
            "curve_ids": ["path_main"],
        }
    )
    assert "bench×3" in text
    assert "enrich" in text.lower() or "增量" in text
