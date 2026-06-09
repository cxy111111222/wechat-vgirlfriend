from __future__ import annotations

import re
from pathlib import Path

from api.config import settings


def suggest_scene_prompt_from_skill(
    *,
    skill_id: str = "weixin-human-chat",
    contact: str = "",
) -> dict[str, object]:
    skill_path = _skill_path(skill_id)
    if not skill_path.exists():
        raise FileNotFoundError(f"未找到 skill 文件: {skill_path}")

    text = skill_path.read_text(encoding="utf-8", errors="ignore")
    mood = _infer_mood(text)
    name = (contact or _infer_contact(text) or "这位联系人").strip()
    prompt = (
        f"为{name}设计一个恰到好处的微信聊天背景场景。"
        f"整体气质：{mood['tone']}。"
        f"空间建议：{mood['place']}。"
        f"光线建议：{mood['lighting']}。"
        f"元素建议：{mood['props']}。"
        "约束：简洁真实、不过度花哨、视角稳定、适合长时间聊天观看。"
    )
    return {
        "prompt": prompt,
        "skill_id": skill_id,
        "skill_path": str(skill_path),
        "mood": mood,
    }


def _skill_path(skill_id: str) -> Path:
    return Path.home() / ".openclaw" / "workspace" / "skills" / skill_id / "SKILL.md"


def _infer_contact(text: str) -> str:
    m = re.search(r"##\s*关于\s+([^\n]+)", text)
    if m:
        return m.group(1).strip()
    m = re.search(r"name:\s*([^\n]+)", text)
    if m:
        raw = m.group(1).strip()
        if raw and raw != "weixin-human-chat":
            return raw.replace("-", " ")
    return ""


def _infer_mood(text: str) -> dict[str, str]:
    t = text.lower()
    playful = _count(t, ["哈哈", "调侃", "幽默", "可爱", "撒娇", "表情包"])
    calm = _count(t, ["安静", "温柔", "治愈", "慢", "稳定", "陪伴"])
    tech = _count(t, ["代码", "python", "项目", "blender", "技术", "调试"])
    urgent = _count(t, ["催促", "快点", "推进", "着急", "效率"])

    if tech >= max(playful, calm) + 1:
        return {
            "tone": "克制、专注、略带未来感",
            "lighting": "中性偏冷，主光柔和",
            "place": "简洁工作台+窗边城市夜景",
            "props": "少量显示器、键盘、绿植",
        }
    if playful >= max(calm, tech):
        return {
            "tone": "轻松、亲近、偏生活感",
            "lighting": "暖色柔光，局部彩色点缀",
            "place": "温馨小客厅或咖啡角",
            "props": "抱枕、马克杯、小摆件、绿植",
        }
    if calm >= urgent:
        return {
            "tone": "安静、治愈、不过度装饰",
            "lighting": "自然暖光，低对比",
            "place": "靠窗书桌或简约卧室角落",
            "props": "台灯、书本、小盆栽",
        }
    return {
        "tone": "稳重、舒缓、能减压",
        "lighting": "暖中性光，避免刺眼高饱和",
        "place": "简洁室内休息区",
        "props": "桌面、长椅、绿植、软装",
    }


def _count(text: str, words: list[str]) -> int:
    return sum(1 for w in words if w in text)
