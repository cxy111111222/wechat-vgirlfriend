"""WebSocket hub for Avatar Studio real-time events."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import WebSocket
from starlette.websockets import WebSocketDisconnect


class StudioHub:
    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()
        self._filters: dict[WebSocket, str | None] = {}
        self._lock = asyncio.Lock()

    @property
    def viewer_count(self) -> int:
        return len(self._clients)

    async def connect(self, ws: WebSocket, conversation_id: str | None = None) -> None:
        await ws.accept()
        async with self._lock:
            self._clients.add(ws)
            self._filters[ws] = conversation_id

    async def disconnect(self, ws: WebSocket) -> None:
        async with self._lock:
            self._clients.discard(ws)
            self._filters.pop(ws, None)

    async def broadcast(self, event: str, payload: dict[str, Any]) -> None:
        msg = json.dumps({"event": event, "payload": payload}, ensure_ascii=False)
        conv_id = payload.get("conversation_id")
        dead: list[WebSocket] = []
        async with self._lock:
            clients = list(self._clients)
        for ws in clients:
            filt = self._filters.get(ws)
            if filt and conv_id and filt != conv_id:
                continue
            try:
                await ws.send_text(msg)
            except Exception:
                dead.append(ws)
        for ws in dead:
            await self.disconnect(ws)

    def broadcast_sync(self, event: str, payload: dict[str, Any]) -> None:
        import asyncio

        try:
            loop = asyncio.get_running_loop()
            loop.create_task(self.broadcast(event, payload))
        except RuntimeError:
            asyncio.run(self.broadcast(event, payload))


studio_hub = StudioHub()


async def ws_studio_loop(ws: WebSocket, conversation_id: str | None = None) -> None:
    await studio_hub.connect(ws, conversation_id)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await studio_hub.disconnect(ws)
