"""LLM client (OpenAI-compatible: DeepSeek / 通义等)."""

from __future__ import annotations

import json
from typing import Any

import httpx

from api.config import settings
from orchestrator.asset_catalog import catalog_summary_for_llm
from orchestrator.scene_planner import build_stub_operations
from orchestrator.summary_context import format_scene_context

SYSTEM_PROMPT = """你是通用 3D 场景编排助手，根据用户描述生成户外/园林/城市/自然场景的 Scene DSL。
只输出合法 JSON：{"operations": [...]}，不要 bpy 脚本或解释文字。

## 操作类型 op
- add_environment：环境地面与天空
- add_curve：小路/河道样条（layout 引用 curve_id）
- spawn_flower：花卉（species 枚举）
- spawn_prop：通用物体（kind 枚举，无库时程序化）
- place_asset：从本地 CC0 资产库放置真实模型（asset_id 或 kind/tag）
- update_environment：仅改地面/天空 preset（enrich 改天气时用）
- add_animation / add_particles / set_camera / place_asset / remove（可按 id 或 filter.kind/species 删除）

## add_environment.preset
spring_meadow_overcast, summer_garden_bright, autumn_path_warm, winter_snow_soft,
forest_floor, urban_plaza, beach_sand, courtyard_stone

## spawn_flower.species
cherry_blossom, rose, lavender, sunflower, tulip

## spawn_prop.kind（树木/设施/自然物，不仅限于花）
pine_tree, broad_tree, palm_tree, bush, rock, boulder, bench, street_lamp,
pavilion, fence, grass_patch, pond, low_wall, building_block, path_marker

## layout
{"type":"scatter","area_m2":40} 或 {"type":"along_curve","curve_id":"path_main","side":"both","spacing_m2":2}

## 示例（公园混合场景）
{"operations":[
  {"op":"add_environment","preset":"spring_meadow_overcast"},
  {"op":"add_curve","id":"path_main","preset":"gentle_s_curve","length_m":24},
  {"op":"spawn_flower","species":"cherry_blossom","count":10,"layout":{"type":"along_curve","curve_id":"path_main","side":"both","spacing_m2":2}},
  {"op":"spawn_prop","kind":"bench","count":3,"layout":{"type":"along_curve","curve_id":"path_main","side":"left","spacing_m":4}},
  {"op":"spawn_prop","kind":"rock","count":5,"layout":{"type":"scatter","area_m2":30}},
  {"op":"place_asset","kind":"bush","count":4,"layout":{"type":"scatter","area_m2":25}},
  {"op":"set_camera","preset":"path_overview"}
]}"""


def _system_prompt() -> str:
    base = SYSTEM_PROMPT + "\n\n" + catalog_summary_for_llm()
    return base


async def call_llm(user_prompt: str, scene_summary: dict[str, Any] | None = None) -> dict[str, Any]:
    api_key = settings.effective_llm_api_key
    if not api_key:
        return _stub_dsl_response(user_prompt, scene_summary)

    system = _system_prompt()
    if scene_summary:
        system += (
            "\n\n当前为 enrich 模式：只输出增量 operations。"
            "可 spawn_flower/spawn_prop 添加、remove 删除、update_environment 改环境。"
            "不要重复 add_environment、add_curve、set_camera，除非用户明确要求。"
        )
    messages = [{"role": "system", "content": system}]
    if scene_summary:
        messages.append(
            {
                "role": "user",
                "content": "当前场景状态:\n" + format_scene_context(scene_summary),
            }
        )
    messages.append({"role": "user", "content": user_prompt})

    payload: dict[str, Any] = {
        "model": settings.llm_model,
        "messages": messages,
        "response_format": {"type": "json_object"},
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            _chat_completions_url(settings.llm_base_url),
            headers={"Authorization": f"Bearer {api_key}"},
            json=payload,
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        return json.loads(content)


def call_llm_sync(user_prompt: str, scene_summary: dict[str, Any] | None = None) -> dict[str, Any]:
    import asyncio

    return asyncio.run(call_llm(user_prompt, scene_summary))


def _chat_completions_url(base_url: str) -> str:
    base = base_url.rstrip("/")
    if base.endswith("/v1"):
        return f"{base}/chat/completions"
    return f"{base}/v1/chat/completions"


def _stub_dsl_response(prompt: str, scene_summary: dict[str, Any] | None) -> dict[str, Any]:
    return {"operations": build_stub_operations(prompt, scene_summary)}
