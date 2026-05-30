from __future__ import annotations

from openai import OpenAI
from rich.console import Console

from wechat_distill.config import AppConfig
from wechat_distill.distill.prompts import MAP_PROMPT, REDUCE_PROMPT, SKILL_SPEC

console = Console()

FOCUS_DESC = {
    "me": "主要提炼「我」在对话中的表达习惯、决策与知识（供 AI 模仿我的风格）",
    "them": "主要提炼「对方」的沟通风格、领域知识与协作偏好（供 AI 更好理解/配合此人）",
    "both": "同时提炼双方的可复用模式",
}


class DeepSeekDistiller:
    def __init__(self, cfg: AppConfig):
        if not cfg.deepseek.api_key:
            raise ValueError(
                "未配置 DeepSeek API Key。请在 .env 设置 DEEPSEEK_API_KEY 或 config.yaml"
            )
        self.cfg = cfg
        self.client = OpenAI(
            api_key=cfg.deepseek.api_key,
            base_url=cfg.deepseek.base_url.rstrip("/") + "/v1",
        )

    def _chat(self, system: str, user: str) -> str:
        resp = self.client.chat.completions.create(
            model=self.cfg.deepseek.model,
            temperature=self.cfg.deepseek.temperature,
            max_tokens=self.cfg.deepseek.max_tokens,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        return (resp.choices[0].message.content or "").strip()

    def map_chunk(self, contact: str, chunk: str, style_profile: str = "") -> str:
        extra = self.cfg.skill.extra_instructions
        extra_block = f"\n额外要求：{extra}" if extra else ""
        profile_block = f"\n风格统计画像（用于校准规则）：\n{style_profile}\n" if style_profile else ""
        user = MAP_PROMPT.format(
            contact=contact,
            chunk=chunk,
            extra=extra_block,
            style_profile_block=profile_block,
        )
        return self._chat(
            "你从聊天记录中提取可复用的协作知识与真人聊天策略，输出简洁 Markdown 笔记。",
            user,
        )

    def reduce_notes(self, contact: str, notes: list[str], style_profile: str = "") -> str:
        focus = self.cfg.skill.focus
        focus_desc = FOCUS_DESC.get(focus, FOCUS_DESC["them"])
        extra = self.cfg.skill.extra_instructions
        extra_block = f"\n用户额外要求：{extra}" if extra else ""
        profile_block = f"\n风格统计画像（用于校准规则）：\n{style_profile}\n" if style_profile else ""
        combined = "\n\n---\n\n".join(
            f"### 片段 {i + 1}\n{n}" for i, n in enumerate(notes)
        )
        user = REDUCE_PROMPT.format(
            contact=contact,
            focus_desc=focus_desc,
            skill_spec=SKILL_SPEC,
            extra=extra_block,
            style_profile_block=profile_block,
            notes=combined,
        )
        return self._chat(
            "你编写符合 Cursor 规范的 SKILL.md，目标是让微信回复更像真人，只输出文件内容。",
            user,
        )

    def distill(self, contact: str, chunks: list[str], style_profile: str = "") -> str:
        if not chunks:
            raise ValueError("没有可蒸馏的聊天内容")

        notes: list[str] = []
        for i, chunk in enumerate(chunks):
            console.print(f"  [dim]蒸馏片段 {i + 1}/{len(chunks)}…[/dim]")
            notes.append(self.map_chunk(contact, chunk, style_profile=style_profile))

        console.print("  [dim]合并为 SKILL.md…[/dim]")
        return self.reduce_notes(contact, notes, style_profile=style_profile)
