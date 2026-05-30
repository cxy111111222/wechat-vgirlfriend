from __future__ import annotations

from wechat_distill.models import ChatMessage


def messages_to_transcript(
    messages: list[ChatMessage],
    contact_name: str,
    focus: str = "them",
) -> str:
    their = contact_name or "对方"
    lines = []
    for m in messages:
        if focus == "me" and not m.is_sender:
            continue
        if focus == "them" and m.is_sender:
            continue
        lines.append(m.format_line(their_label=their))
    return "\n".join(lines)


def chunk_messages(messages: list[ChatMessage], max_chars: int) -> list[str]:
    """按字符数分块，返回每块的 transcript 文本。"""
    chunks: list[str] = []
    buf: list[str] = []
    size = 0

    for m in messages:
        line = m.format_line()
        line_len = len(line) + 1
        if size + line_len > max_chars and buf:
            chunks.append("\n".join(buf))
            buf = []
            size = 0
        buf.append(line)
        size += line_len

    if buf:
        chunks.append("\n".join(buf))
    return chunks
