from __future__ import annotations

import re
from pathlib import Path


def _ensure_frontmatter(content: str, fallback_name: str) -> str:
    content = content.strip()
    if content.startswith("---"):
        return content + "\n"
    # 模型偶尔漏掉 frontmatter
    name = re.sub(r"[^\w-]", "-", fallback_name.lower())[:64]
    header = f"""---
name: {name}
description: >-
  基于与特定联系人的微信聊天记录蒸馏的协作知识。在需要理解该联系人沟通风格、
  领域偏好或协作习惯时使用。
disable-model-invocation: true
---

"""
    return header + content + "\n"


def write_skill(content: str, output_path: Path, skill_name: str) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    text = _ensure_frontmatter(content, skill_name)
    output_path.write_text(text, encoding="utf-8")
    return output_path
