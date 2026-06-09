"""Prompt → LLM → validate → Scene DSL."""

from __future__ import annotations

from typing import Any

from api.config import settings
from orchestrator.content_guard import ensure_rich_content
from orchestrator.llm_client import call_llm_sync
from orchestrator.normalize import normalize_operations, prefer_place_asset
from orchestrator.validator import apply_rules, validate_scene_dsl


def _wrap_dsl(session_id: str, mode: str, operations: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "version": 1,
        "session_id": session_id,
        "mode": mode,
        "operations": operations,
        "export": {
            "glb": {"animations": True, "apply_modifiers": True},
        },
        "budget": {"max_triangles": 400_000},
    }


def build_scene_dsl(
    prompt: str,
    session_id: str,
    mode: str,
    scene_summary: dict[str, Any] | None = None,
    reference_image_urls: list[str] | None = None,
) -> dict[str, Any]:
    _ = reference_image_urls  # Phase 3: VL reference images

    llm_payload = call_llm_sync(prompt, scene_summary)
    operations = normalize_operations(
        llm_payload.get("operations", []), prompt, mode=mode, scene_summary=scene_summary
    )
    operations = ensure_rich_content(operations, prompt, mode, scene_summary)
    operations = [prefer_place_asset(o) for o in operations]
    dsl = apply_rules(_wrap_dsl(session_id, mode, operations), prompt=prompt)

    errors = validate_scene_dsl(dsl, settings.schema_path)
    if errors:
        retry_payload = call_llm_sync(
            f"只输出 Scene DSL JSON。每条操作必须有 op 字段（不是 type）。"
            f"修正错误: {errors[:3]}\n原需求: {prompt}",
            scene_summary,
        )
        operations = normalize_operations(
            retry_payload.get("operations", []), prompt, mode=mode, scene_summary=scene_summary
        )
        operations = ensure_rich_content(operations, prompt, mode, scene_summary)
        operations = [prefer_place_asset(o) for o in operations]
        if not operations:
            from orchestrator.scene_planner import build_stub_operations

            operations = build_stub_operations(prompt, scene_summary)
        dsl = apply_rules(_wrap_dsl(session_id, mode, operations), prompt=prompt)
        errors = validate_scene_dsl(dsl, settings.schema_path)
        if errors:
            from orchestrator.scene_planner import build_stub_operations

            operations = build_stub_operations(prompt, scene_summary)
            dsl = apply_rules(_wrap_dsl(session_id, mode, operations), prompt=prompt)
            errors = validate_scene_dsl(dsl, settings.schema_path)
            if errors:
                raise ValueError(f"Scene DSL validation failed: {errors[:5]}")

    return dsl
