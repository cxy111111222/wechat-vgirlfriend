"""JSON Schema validation and rule-engine corrections."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jsonschema

from orchestrator.enums import PROP_KINDS, SPECIES
from orchestrator.mapping import clamp_prop_kind, clamp_species


def load_schema(schema_path: str | Path) -> dict[str, Any]:
    with open(schema_path, encoding="utf-8") as f:
        return json.load(f)


def validate_scene_dsl(dsl: dict[str, Any], schema_path: str | Path) -> list[str]:
    schema = load_schema(schema_path)
    validator = jsonschema.Draft202012Validator(schema)
    errors = sorted(validator.iter_errors(dsl), key=lambda e: e.path)
    return [e.message for e in errors]


def apply_rules(dsl: dict[str, Any], max_triangles: int = 400_000, prompt: str = "") -> dict[str, Any]:
    """Clamp counts, map unknown species/kinds using prompt hints."""
    budget = dsl.setdefault("budget", {})
    budget.setdefault("max_triangles", max_triangles)
    hint = prompt or dsl.get("_prompt", "")

    for op in dsl.get("operations", []):
        if op.get("op") == "spawn_flower":
            species = op.get("species", "")
            if species not in SPECIES:
                op["species"] = clamp_species(species, hint) if hint else "cherry_blossom"
            count = op.get("count", 1)
            if count > 50:
                op["count"] = 50
        elif op.get("op") == "spawn_prop":
            kind = op.get("kind", "")
            if kind not in PROP_KINDS:
                op["kind"] = clamp_prop_kind(kind, hint) if hint else "bush"
            count = op.get("count", 1)
            if count > 40:
                op["count"] = 40

    return dsl
