import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from api.main import app

c = TestClient(app)
h = c.get("/health").json()
print("health", h.get("ok"), h.get("db"))
conv = c.post("/api/v1/conversations", json={"title": "test"}).json()
print("conv", conv["id"])
msg = c.post(f"/api/v1/conversations/{conv['id']}/messages", json={"content": "你好"}).json()
print("assistant", (msg.get("assistant_msg") or {}).get("content", "")[:60])
ing = c.post(
    "/hooks/openclaw/ingest",
    json={
        "openclaw_session_key": "wechat:test_wxid",
        "messages": [
            {"role": "user", "content": "hi", "channel": "wechat", "external_id": "e1"},
            {"role": "assistant", "content": "hello", "channel": "wechat"},
        ],
    },
).json()
print("ingest", ing)
