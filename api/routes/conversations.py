"""Avatar Studio — conversation CRUD."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from api.models.studio_schemas import ConversationCreate, ConversationOut, ConversationPatch
from api.services import studio_db

router = APIRouter(prefix="/api/v1/conversations", tags=["studio-conversations"])


def _out(row: dict) -> ConversationOut:
    return ConversationOut(**row)


@router.post("", response_model=ConversationOut)
def create_conversation(body: ConversationCreate) -> ConversationOut:
    row = studio_db.create_conversation(
        title=body.title or "对话",
        channel="mixed",
        peer_id=body.peer_id,
    )
    return _out(row)


@router.get("/primary", response_model=ConversationOut)
def get_primary_conversation() -> ConversationOut:
    return _out(studio_db.get_or_create_primary_conversation())


@router.get("", response_model=dict)
def list_conversations(limit: int = 50) -> dict:
    items = [_out(r) for r in studio_db.list_conversations(limit=limit)]
    return {"items": items}


@router.get("/{conversation_id}", response_model=ConversationOut)
def get_conversation(conversation_id: str) -> ConversationOut:
    primary = studio_db.get_or_create_primary_conversation()
    if conversation_id != primary["id"]:
        return _out(primary)
    row = studio_db.get_conversation(conversation_id)
    if not row:
        raise HTTPException(404, "Conversation not found")
    return _out(row)


@router.patch("/{conversation_id}", response_model=ConversationOut)
def patch_conversation(conversation_id: str, body: ConversationPatch) -> ConversationOut:
    if not studio_db.get_conversation(conversation_id):
        raise HTTPException(404, "Conversation not found")
    row = studio_db.update_conversation(conversation_id, title=body.title)
    return _out(row)  # type: ignore[arg-type]


@router.delete("/{conversation_id}")
def delete_conversation(conversation_id: str) -> dict:
    if not studio_db.delete_conversation(conversation_id):
        raise HTTPException(404, "Conversation not found")
    return {"ok": True}
