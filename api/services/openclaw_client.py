"""OpenClaw Gateway client — routes web chat through the same agent as WeChat."""

from __future__ import annotations

from typing import Any

import httpx

from api.config import settings


async def chat_completion(
    *,
    session_key: str,
    user_message: str,
    system_hint: str | None = None,
) -> str:
    """Call OpenClaw `/v1/chat/completions` (same agent/session as WeChat)."""
    reply, err = await _try_openclaw(session_key, user_message, system_hint)
    if reply:
        return reply
    if settings.openclaw_allow_llm_fallback:
        return _fallback_llm(user_message)
    if err:
        return f"OpenClaw 暂时不可用：{err}"
    return "OpenClaw 未返回有效回复，请检查 Gateway 是否已启动。"


async def _try_openclaw(
    session_key: str,
    user_message: str,
    system_hint: str | None,
) -> tuple[str | None, str | None]:
    base = (settings.openclaw_gateway_url or "").rstrip("/")
    if not base:
        return None, "未配置 OPENCLAW_GATEWAY_URL"

    token = settings.effective_openclaw_gateway_token
    headers: dict[str, str] = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    headers["x-openclaw-session-key"] = session_key

    messages: list[dict[str, str]] = []
    if system_hint:
        messages.append({"role": "system", "content": system_hint})
    messages.append({"role": "user", "content": user_message})

    payload = {
        "model": settings.openclaw_model,
        "messages": messages,
        "user": session_key,
    }
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            r = await client.post(f"{base}/v1/chat/completions", headers=headers, json=payload)
            if r.status_code >= 400:
                detail = _response_snippet(r)
                return None, f"HTTP {r.status_code}: {detail}"
            data = _parse_json_response(r)
            if data is None:
                return None, "Gateway 返回了非 JSON 响应（请确认已启用 chat/completions 并重启 Gateway）"
            content = _extract_content(data)
            if content:
                return content, None
            return None, "响应中没有 assistant 内容"
    except httpx.TimeoutException:
        return None, "请求超时"
    except Exception as exc:
        return None, str(exc) or "连接失败"


def _parse_json_response(r: httpx.Response) -> dict[str, Any] | None:
    ctype = (r.headers.get("content-type") or "").lower()
    if "application/json" not in ctype and not r.text.strip().startswith("{"):
        return None
    try:
        data = r.json()
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def _response_snippet(r: httpx.Response) -> str:
    text = (r.text or "").strip()
    if not text:
        return r.reason_phrase or ""
    if text.lstrip().startswith("<!DOCTYPE") or text.lstrip().startswith("<html"):
        return "Gateway 未启用 chat/completions 端点"
    return text[:160]


def _extract_content(data: dict[str, Any]) -> str | None:
    choices = data.get("choices") or []
    if not choices:
        return None
    msg = choices[0].get("message") or {}
    content = msg.get("content")
    if isinstance(content, str) and content.strip():
        return content.strip()
    return None


def _fallback_llm(user_message: str) -> str:
    api_key = settings.effective_llm_api_key
    if not api_key:
        return f"你好！我已收到：「{user_message[:80]}」。（OpenClaw 与 LLM 均未配置）"
    messages = [
        {
            "role": "system",
            "content": "你是 Avatar Studio 对话助手，用简短自然的中文回复，1-3 句。",
        },
        {"role": "user", "content": user_message},
    ]
    try:
        with httpx.Client(timeout=60.0) as client:
            r = client.post(
                _chat_url(settings.llm_base_url),
                headers={"Authorization": f"Bearer {api_key}"},
                json={"model": settings.llm_model, "messages": messages},
            )
            r.raise_for_status()
            content = r.json()["choices"][0]["message"]["content"]
            return (content or "").strip() or "你好，有什么可以帮你？"
    except Exception:
        return "你好，有什么可以帮你？"


def _chat_url(base_url: str) -> str:
    base = base_url.rstrip("/")
    if base.endswith("/v1"):
        return f"{base}/chat/completions"
    return f"{base}/v1/chat/completions"


def chat_completion_sync(session_key: str, user_message: str, system_hint: str | None = None) -> str:
    import asyncio

    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            import concurrent.futures

            with concurrent.futures.ThreadPoolExecutor() as pool:
                return pool.submit(
                    asyncio.run,
                    chat_completion(session_key=session_key, user_message=user_message, system_hint=system_hint),
                ).result()
        return loop.run_until_complete(
            chat_completion(session_key=session_key, user_message=user_message, system_hint=system_hint)
        )
    except RuntimeError:
        return asyncio.run(
            chat_completion(session_key=session_key, user_message=user_message, system_hint=system_hint)
        )
