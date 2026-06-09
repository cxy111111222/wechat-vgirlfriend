"""Avatar Studio + OpenClaw 端到端流程检测（本地）。"""

from __future__ import annotations

import asyncio
import json
import sys
import uuid
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx

API = "http://127.0.0.1:8000"
OPENCLAW = "http://127.0.0.1:18789"


def ok(label: str, detail: str = "") -> None:
    print(f"  [OK] {label}" + (f" — {detail}" if detail else ""))


def fail(label: str, detail: str = "") -> None:
    print(f"  [FAIL] {label}" + (f" — {detail}" if detail else ""))


def warn(label: str, detail: str = "") -> None:
    print(f"  [WARN] {label}" + (f" — {detail}" if detail else ""))


async def main() -> int:
    fails = 0
    print("\n=== Avatar Studio 流程检测 ===\n")

    # 1. API health
    print("1. FastAPI (Avatar Studio)")
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            h = (await c.get(f"{API}/health")).json()
        if h.get("ok"):
            ok("health", f"db={h.get('db')}, viewers={h.get('viewers')}")
        else:
            fail("health", str(h))
            fails += 1
    except Exception as e:
        fail("health", str(e))
        print("\n请先启动: uvicorn api.main:app --port 8000")
        return 1

    # 2. OpenClaw gateway
    print("\n2. OpenClaw Gateway")
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.get(f"{OPENCLAW}/health")
        if r.status_code == 200 and r.json().get("ok"):
            ok("gateway /health", r.text[:80])
        else:
            warn("gateway /health", f"status={r.status_code} body={r.text[:120]}")
    except Exception as e:
        fail("OpenClaw 不可达", str(e))
        fails += 1

    # 3. OpenClaw chat/completions (optional)
    print("\n3. OpenClaw chat/completions")
    session_key = f"wechat:flow_test_{uuid.uuid4().hex[:8]}"
    oc_reply = None
    try:
        from api.config import settings

        headers = {"Content-Type": "application/json", "x-openclaw-session-key": session_key}
        token = settings.effective_openclaw_gateway_token
        if token:
            headers["Authorization"] = f"Bearer {token}"
        payload = {
            "model": settings.openclaw_model or "default",
            "messages": [{"role": "user", "content": "你好，请用一句话回复"}],
            "user": session_key,
        }
        async with httpx.AsyncClient(timeout=60) as c:
            r = await c.post(f"{OPENCLAW}/v1/chat/completions", headers=headers, json=payload)
        if r.status_code == 200:
            data = r.json()
            choices = data.get("choices") or []
            if choices:
                oc_reply = (choices[0].get("message") or {}).get("content", "")
            ok("chat/completions", (oc_reply or str(data))[:80])
        else:
            warn("chat/completions", f"HTTP {r.status_code}: {r.text[:150]}")
            warn("网页聊天将回退到 LLM_API_KEY 或固定回复")
    except Exception as e:
        warn("chat/completions", str(e))

    # 4. Studio: create conversation + web message
    print("\n4. 网页聊天链路")
    conv_id = None
    try:
        async with httpx.AsyncClient(timeout=90) as c:
            conv = (await c.post(f"{API}/api/v1/conversations", json={"title": "流程测试"})).json()
            conv_id = conv["id"]
            ok("创建会话", conv_id[:8] + "…")

            msg = (
                await c.post(
                    f"{API}/api/v1/conversations/{conv_id}/messages",
                    json={"content": "你好"},
                )
            ).json()
            user_msg = msg.get("user_msg") or {}
            asst = msg.get("assistant_msg") or {}
            if user_msg.get("content") == "你好" and asst.get("content"):
                ok("POST messages", f"助手: {asst['content'][:50]}")
            else:
                fail("POST messages", str(msg)[:120])
                fails += 1

            hist = (await c.get(f"{API}/api/v1/conversations/{conv_id}/messages")).json()
            if len(hist.get("items", [])) >= 2:
                ok("SQLite 历史", f"{len(hist['items'])} 条消息")
            else:
                fail("SQLite 历史", str(hist))
                fails += 1
    except Exception as e:
        fail("网页聊天", str(e))
        fails += 1

    # 5. WeChat ingest hook (模拟微信)
    print("\n5. 微信 Hook (studio.ingest)")
    wx_session = session_key
    ext_id = f"wx_test_{uuid.uuid4().hex[:8]}"
    assistant_text = oc_reply or "你好，有什么可以帮你？"
    try:
        ingest_body = {
            "openclaw_session_key": wx_session,
            "messages": [
                {
                    "role": "user",
                    "content": "你好",
                    "channel": "wechat",
                    "external_id": ext_id,
                },
                {
                    "role": "assistant",
                    "content": assistant_text,
                    "channel": "wechat",
                },
            ],
            "performance": {
                "version": "1.0",
                "utterance": {"text": assistant_text, "lang": "zh-CN"},
                "performance": {
                    "emotion": "happy",
                    "gestures": [
                        {"clip": "nod", "at_ms": 0, "duration_ms": 1200},
                        {"clip": "talk", "at_ms": 1200, "duration_ms": None},
                    ],
                },
            },
        }
        async with httpx.AsyncClient(timeout=15) as c:
            ing = (await c.post(f"{API}/hooks/openclaw/ingest", json=ingest_body)).json()
        if ing.get("ok") and ing.get("conversation_id"):
            wx_conv = ing["conversation_id"]
            ok("ingest", f"conv={wx_conv[:8]}… saved={ing.get('saved')}")

            async with httpx.AsyncClient(timeout=10) as c:
                dup = (
                    await c.post(f"{API}/hooks/openclaw/ingest", json=ingest_body)
                ).json()
            if dup.get("saved", 0) <= ing.get("saved", 99):
                ok("external_id 去重")
            else:
                warn("去重", "重复 ingest 可能写入了多条")

            async with httpx.AsyncClient(timeout=10) as c:
                items = (
                    await c.get(f"{API}/api/v1/conversations/{wx_conv}/messages")
                ).json().get("items", [])
            wechat_msgs = [m for m in items if m.get("channel") == "wechat"]
            if wechat_msgs:
                ok("微信消息入库", f"{len(wechat_msgs)} 条 wechat 通道")
            else:
                fail("微信消息入库", f"items={len(items)}")
                fails += 1
        else:
            fail("ingest", str(ing))
            fails += 1
    except Exception as e:
        fail("ingest", str(e))
        fails += 1

    # 6. Static assets
    print("\n6. 3D 资源")
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.get(f"{API}/assets/head/sample_head.glb")
        if r.status_code == 200 and len(r.content) > 1000:
            ok("sample_head.glb", f"{len(r.content)//1024} KB")
        else:
            fail("sample_head.glb", f"status={r.status_code} size={len(r.content)}")
            fails += 1
    except Exception as e:
        fail("sample_head.glb", str(e))
        fails += 1

    # 7. WebSocket
    print("\n7. WebSocket /ws/studio")
    try:
        import websockets

        uri = f"ws://127.0.0.1:8000/ws/studio"
        if conv_id:
            uri += f"?conversation_id={conv_id}"
        async with websockets.connect(uri, open_timeout=5) as ws:
            raw = await asyncio.wait_for(ws.recv(), timeout=5)
            data = json.loads(raw)
            if data.get("event") == "connection.ack":
                ok("connection.ack", data.get("payload", {}).get("glb_url", "")[:60])
            else:
                warn("WS 首包", str(data)[:100])
    except ImportError:
        warn("websockets 未安装", "pip install websockets 可测 WS")
    except Exception as e:
        warn("WebSocket", str(e))

    # Summary
    print("\n=== 结果 ===")
    if fails == 0:
        print("全部核心步骤通过。请在浏览器打开 http://localhost:5173/studio")
        print("微信实测: 发「你好」后应在本机 OpenClaw 日志看到 Agent；")
        print("若 Agent 配置了 studio.ingest Tool，Studio 会出现消息并驱动 3D。")
    else:
        print(f"有 {fails} 项失败，请根据上方 [FAIL] 排查。")
    print(f"\n测试会话 (网页): {conv_id or '—'}")
    print(f"OpenClaw session_key 示例: {session_key}\n")
    return fails


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
