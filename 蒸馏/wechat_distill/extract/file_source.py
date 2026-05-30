from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from wechat_distill.models import ChatMessage

# 常见导出 TXT 行: 2024-01-01 12:00:00 张三\n内容
TXT_LINE = re.compile(
    r"^(\d{4}[-/]\d{1,2}[-/]\d{1,2}\s+\d{1,2}:\d{2}(?::\d{2})?)\s+(.+?)$"
)


def load_from_file(path: Path, max_messages: int) -> list[ChatMessage]:
    suffix = path.suffix.lower()
    if suffix == ".json":
        return _load_json(path, max_messages)
    if suffix in (".txt", ".log"):
        return _load_txt(path, max_messages)
    raise ValueError(f"不支持的文件格式: {suffix}，请使用 .json 或 .txt")


def _load_json(path: Path, max_messages: int) -> list[ChatMessage]:
    data = json.loads(path.read_text(encoding="utf-8"))
    items = data if isinstance(data, list) else data.get("messages") or data.get("msgs") or []
    # 兼容历史导出：仅出现 True + None（无 False）时，None 常表示“对方”
    sender_marks = [_parse_is_sender(item) for item in items[:max_messages]]
    has_true = any(v is True for v in sender_marks)
    has_false = any(v is False for v in sender_marks)
    has_unknown = any(v is None for v in sender_marks)
    legacy_null_as_them = has_true and (not has_false) and has_unknown

    out: list[ChatMessage] = []
    for i, item in enumerate(items):
        if i >= max_messages:
            break
        content = (item.get("msg") or item.get("content") or item.get("StrContent") or "").strip()
        if not content:
            continue
        ts = int(item.get("CreateTime") or item.get("create_time") or item.get("time") or 0)
        sender = _parse_is_sender(item)
        if sender is None and legacy_null_as_them:
            sender = False
        out.append(
            ChatMessage(
                talker=str(item.get("talker") or item.get("wxid") or ""),
                is_sender=sender,
                content=content,
                create_time=ts,
                type_name=str(item.get("type_name") or "text"),
            )
        )
    out.sort(key=lambda x: x.create_time)
    return out


def _load_txt(path: Path, max_messages: int) -> list[ChatMessage]:
    lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    out: list[ChatMessage] = []
    current_ts = 0
    current_who = ""
    buf: list[str] = []

    def flush():
        nonlocal buf
        if buf and current_who:
            from datetime import datetime

            try:
                dt = datetime.strptime(current_ts_str, "%Y-%m-%d %H:%M:%S")
            except ValueError:
                try:
                    dt = datetime.strptime(current_ts_str, "%Y-%m-%d %H:%M")
                except ValueError:
                    dt = datetime.now()
            out.append(
                ChatMessage(
                    talker=current_who,
                    is_sender=False,
                    content="\n".join(buf).strip(),
                    create_time=int(dt.timestamp()),
                )
            )
        buf = []

    current_ts_str = ""
    for line in lines:
        m = TXT_LINE.match(line.strip())
        if m:
            flush()
            current_ts_str = m.group(1).replace("/", "-")
            current_who = m.group(2)
            if len(out) >= max_messages:
                break
        elif line.strip():
            buf.append(line.strip())
    flush()
    return out[:max_messages]


def _parse_is_sender(item: dict[str, Any]) -> bool | None:
    raw = item.get("is_sender")
    if raw is None:
        raw = item.get("IsSender")
    if raw is None:
        return None
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, (int, float)):
        if raw == 1:
            return True
        if raw == 0:
            return False
    if isinstance(raw, str):
        s = raw.strip().lower()
        if s in {"1", "true", "yes", "y"}:
            return True
        if s in {"0", "false", "no", "n"}:
            return False
    return None
