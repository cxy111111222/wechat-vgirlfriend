from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from api.models.studio_schemas import (
    PersonaReplaceRequest,
    PersonaReplaceResponse,
    PersonaScenePromptResponse,
)
from api.services.persona_replace import replace_openclaw_persona
from api.services.persona_scene_prompt import suggest_scene_prompt_from_skill

router = APIRouter(prefix="/api/v1/openclaw", tags=["openclaw-persona"])


@router.post("/persona/replace", response_model=PersonaReplaceResponse)
def replace_persona(body: PersonaReplaceRequest) -> PersonaReplaceResponse:
    try:
        result = replace_openclaw_persona(
            contact=body.contact.strip(),
            deploy_skill_id=body.deploy_skill_id.strip(),
            restart_gateway=body.restart_gateway,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"人设替换失败: {exc}") from exc

    if not result["ok"]:
        raise HTTPException(status_code=500, detail=result.get("output") or "人设替换失败")

    return PersonaReplaceResponse(
        ok=bool(result["ok"]),
        return_code=int(result["return_code"]),
        command=str(result["command"]),
        output=str(result["output"]),
    )


@router.get("/persona/scene-prompt", response_model=PersonaScenePromptResponse)
def get_scene_prompt(
    contact: str = Query(default="", max_length=120),
    skill_id: str = Query(default="weixin-human-chat", max_length=120),
) -> PersonaScenePromptResponse:
    try:
        data = suggest_scene_prompt_from_skill(skill_id=skill_id.strip(), contact=contact.strip())
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"场景推荐词生成失败: {exc}") from exc

    return PersonaScenePromptResponse(
        prompt=str(data["prompt"]),
        skill_id=str(data["skill_id"]),
        skill_path=str(data["skill_path"]),
        mood=dict(data["mood"]),
    )
