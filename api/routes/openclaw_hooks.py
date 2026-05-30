"""OpenClaw hooks — ingest messages + performance."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException

from api.models.studio_schemas import IngestRequest, MessageOut
from api.services.performance_builder import build_performance
from api.services import studio_db
from api.ws.studio_hub import studio_hub

router = APIRouter(prefix="/hooks/openclaw", tags=["openclaw-hooks"])


@router.post("/ingest")
async def ingest(body: IngestRequest) -> dict:
    if body.openclaw_session_key:
        conv = studio_db.ensure_conversation_for_session_key(body.openclaw_session_key)
    else:
        conv = studio_db.get_or_create_primary_conversation()
    conv_id = conv["id"]

    saved: list[dict] = []
    user_text = ""
    for m in body.messages:
        if m.role == "user":
            user_text = m.content
        row = studio_db.insert_message(
            conversation_id=conv_id,
            role=m.role,
            content=m.content,
            channel=m.channel,
            external_id=m.external_id,
            media_url=m.media_url,
        )
        if row:
            saved.append(row)
            await studio_hub.broadcast(
                "message.new",
                {
                    "id": row["id"],
                    "conversation_id": conv_id,
                    "role": row["role"],
                    "content": row["content"],
                    "channel": row["channel"],
                    "media_url": row.get("media_url"),
                    "created_at": row["created_at"],
                },
            )

    performance = body.performance
    if isinstance(performance, dict):
        perf_dict = performance
    elif performance is not None:
        perf_dict = performance.model_dump()
    else:
        assistant = next((s for s in reversed(saved) if s["role"] == "assistant"), None)
        if assistant:
            perf_dict = build_performance(text=assistant["content"], user_text=user_text)
        else:
            perf_dict = None

    assistant_row = next((s for s in reversed(saved) if s["role"] == "assistant"), None)
    if perf_dict and assistant_row:
        if not perf_dict.get("audio") and assistant_row.get("content"):
            from api.services.tts_service import synthesize_with_profile

            tts_result = await synthesize_with_profile(
                assistant_row["content"],
                conversation_id=conv_id,
                message_id=assistant_row["id"],
            )
            audio_url = tts_result.audio_url
            if audio_url:
                studio_db.update_message_audio(
                    assistant_row["id"],
                    audio_url,
                    tts_source=tts_result.source,
                )
                perf_dict = {**perf_dict, "audio": {"url": audio_url}}
            perf_dict = {**perf_dict, "tts_source": tts_result.source}

        studio_db.update_message_performance(
            assistant_row["id"],
            perf_dict,
            audio_url=perf_dict.get("audio", {}).get("url") if isinstance(perf_dict.get("audio"), dict) else None,
            tts_source=perf_dict.get("tts_source"),
        )

        await studio_hub.broadcast(
            "performance.start",
            {
                **perf_dict,
                "conversation_id": conv_id,
                "message_id": assistant_row["id"],
            },
        )
        duration = 8.0
        if isinstance(perf_dict.get("audio"), dict) and perf_dict["audio"].get("url"):
            duration = max(8.0, min(30.0, len(assistant_row.get("content", "")) * 0.12))
        asyncio.create_task(_performance_end(conv_id, assistant_row["id"], duration))

    return {"ok": True, "conversation_id": conv_id, "saved": len(saved)}


@router.post("/performance")
async def performance_only(body: dict) -> dict:
    conv_id = body.get("conversation_id")
    if not conv_id:
        raise HTTPException(400, "conversation_id required")
    await studio_hub.broadcast("performance.start", body)
    mid = body.get("message_id", "")
    if mid:
        asyncio.create_task(_performance_end(conv_id, mid))
    return {"ok": True}


async def _performance_end(conversation_id: str, message_id: str, delay: float = 8.0) -> None:
    await asyncio.sleep(delay)
    await studio_hub.broadcast(
        "performance.end",
        {"conversation_id": conversation_id, "message_id": message_id},
    )
