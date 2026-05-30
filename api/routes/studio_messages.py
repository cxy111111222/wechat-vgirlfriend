"""Avatar Studio — messages + web chat."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException

from api.models.studio_schemas import MessageCreate, MessageOut, MessagePostResponse
from api.services.openclaw_client import chat_completion
from api.services.meme_service import detect_emotion, is_meme_intent, pick_caption, prepare_meme_media
from api.services.performance_builder import build_performance
from api.services import studio_db
from api.ws.studio_hub import studio_hub

router = APIRouter(prefix="/api/v1/conversations", tags=["studio-messages"])


def _msg_out(row: dict) -> MessageOut:
    perf = row.get("performance_json")
    if isinstance(perf, str):
        import json

        try:
            perf = json.loads(perf)
        except json.JSONDecodeError:
            perf = None
    return MessageOut(
        id=row["id"],
        conversation_id=row["conversation_id"],
        role=row["role"],
        content=row["content"],
        channel=row["channel"],
        external_id=row.get("external_id"),
        media_url=row.get("media_url"),
        audio_url=row.get("audio_url"),
        tts_source=row.get("tts_source"),
        performance_json=perf if isinstance(perf, dict) else None,
        created_at=row["created_at"],
    )


@router.get("/{conversation_id}/messages")
def list_messages(conversation_id: str, limit: int = 50, before: str | None = None) -> dict:
    conv = studio_db.get_or_create_primary_conversation()
    conversation_id = conv["id"]
    items = [_msg_out(m) for m in studio_db.list_messages(conversation_id, limit=limit, before=before)]
    return {"items": items}


@router.post("/{conversation_id}/messages", response_model=MessagePostResponse)
async def post_message(conversation_id: str, body: MessageCreate) -> MessagePostResponse:
    conv = studio_db.get_or_create_primary_conversation()
    conversation_id = conv["id"]

    user_row = studio_db.insert_message(
        conversation_id=conversation_id,
        role="user",
        content=body.content,
        channel="web",
    )
    if not user_row:
        raise HTTPException(500, "Failed to save message")
    user_msg = _msg_out(user_row)

    await studio_hub.broadcast(
        "message.new",
        {
            "id": user_msg.id,
            "conversation_id": conversation_id,
            "role": "user",
            "content": user_msg.content,
            "channel": "web",
            "created_at": user_msg.created_at,
        },
    )

    session_key = conv.get("openclaw_session_key") or f"web:{conversation_id}"
    media_url: str | None = None
    if is_meme_intent(body.content):
        media_url = prepare_meme_media(conversation_id)
        assistant_text = pick_caption(detect_emotion(body.content), has_media=bool(media_url))
    else:
        assistant_text = await chat_completion(session_key=session_key, user_message=body.content)

    from api.services.tts_service import synthesize_with_profile

    assistant_row = studio_db.insert_message(
        conversation_id=conversation_id,
        role="assistant",
        content=assistant_text,
        channel="web",
        media_url=media_url,
    )
    if not assistant_row:
        raise HTTPException(500, "Failed to save assistant message")

    tts_result = await synthesize_with_profile(
        assistant_text,
        conversation_id=conversation_id,
        message_id=assistant_row["id"],
    )
    audio_url = tts_result.audio_url
    if audio_url:
        studio_db.update_message_audio(assistant_row["id"], audio_url, tts_source=tts_result.source)

    performance = build_performance(text=assistant_text, user_text=body.content, audio_url=audio_url)
    performance["tts_source"] = tts_result.source
    studio_db.update_message_performance(
        assistant_row["id"],
        performance,
        audio_url=audio_url,
        tts_source=tts_result.source,
    )
    assistant_row = studio_db.get_message(assistant_row["id"]) or assistant_row
    assistant_msg = _msg_out(assistant_row)

    await _broadcast_assistant(conversation_id, assistant_msg, performance)
    return MessagePostResponse(user_msg=user_msg, assistant_msg=assistant_msg)


async def _broadcast_assistant(
    conversation_id: str,
    msg: MessageOut,
    performance: dict,
) -> None:
    await studio_hub.broadcast(
        "message.new",
        {
            "id": msg.id,
            "conversation_id": conversation_id,
            "role": "assistant",
            "content": msg.content,
            "channel": msg.channel,
            "media_url": msg.media_url,
            "tts_source": msg.tts_source,
            "created_at": msg.created_at,
        },
    )
    await studio_hub.broadcast(
        "performance.start",
        {**performance, "conversation_id": conversation_id, "message_id": msg.id},
    )

    async def _end_later() -> None:
        delay = 8.0
        if performance.get("audio", {}).get("url"):
            delay = max(8.0, min(35.0, len(msg.content) * 0.12))
        await asyncio.sleep(delay)
        await studio_hub.broadcast(
            "performance.end",
            {"conversation_id": conversation_id, "message_id": msg.id},
        )

    asyncio.create_task(_end_later())
