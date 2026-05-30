from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def slugify(name: str, max_len: int = 48) -> str:
    s = name.strip().lower()
    s = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", s, flags=re.UNICODE)
    s = re.sub(r"-+", "-", s).strip("-")
    if not s:
        s = "contact-skill"
    return s[:max_len]


@dataclass
class DeepSeekConfig:
    api_key: str = ""
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-chat"
    temperature: float = 0.3
    max_tokens: int = 8192


@dataclass
class WeChatConfig:
    contact: str = ""
    # auto | wx4 | pywxdump
    backend: str = "auto"
    # 微信 4.x：db_storage 路径，留空则自动选最大账号
    xwechat_db_storage: str = ""
    # 微信 3.x：pywxdump 合并库路径
    merge_db_path: str = ""
    my_wxid: str = ""
    since_days: int = 365
    max_messages: int = 8000
    chunk_chars: int = 12000
    include_private: bool = True
    include_group: bool = True


@dataclass
class SkillConfig:
    name: str = ""
    output_dir: str = ".cursor/skills"
    focus: str = "them"  # me | them | both
    extra_instructions: str = ""


@dataclass
class AppConfig:
    project_root: Path
    deepseek: DeepSeekConfig = field(default_factory=DeepSeekConfig)
    wechat: WeChatConfig = field(default_factory=WeChatConfig)
    skill: SkillConfig = field(default_factory=SkillConfig)

    @classmethod
    def load(cls, config_path: Path | None = None) -> AppConfig:
        load_dotenv()
        root = Path.cwd()
        cfg_path = config_path or root / "config.yaml"
        raw = _load_yaml(cfg_path)

        ds_raw = raw.get("deepseek", {})
        wx_raw = raw.get("wechat", {})
        sk_raw = raw.get("skill", {})

        deepseek = DeepSeekConfig(
            api_key=ds_raw.get("api_key") or os.getenv("DEEPSEEK_API_KEY", ""),
            base_url=ds_raw.get("base_url")
            or os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
            model=ds_raw.get("model") or os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
            temperature=float(ds_raw.get("temperature", 0.3)),
            max_tokens=int(ds_raw.get("max_tokens", 8192)),
        )
        wechat = WeChatConfig(
            contact=wx_raw.get("contact", ""),
            backend=wx_raw.get("backend", "auto"),
            xwechat_db_storage=wx_raw.get("xwechat_db_storage", ""),
            merge_db_path=wx_raw.get("merge_db_path", ""),
            my_wxid=wx_raw.get("my_wxid", ""),
            since_days=int(wx_raw.get("since_days", 365)),
            max_messages=int(wx_raw.get("max_messages", 8000)),
            chunk_chars=int(wx_raw.get("chunk_chars", 12000)),
            include_private=bool(wx_raw.get("include_private", True)),
            include_group=bool(wx_raw.get("include_group", True)),
        )
        skill = SkillConfig(
            name=sk_raw.get("name", ""),
            output_dir=sk_raw.get("output_dir", ".cursor/skills"),
            focus=sk_raw.get("focus", "them"),
            extra_instructions=sk_raw.get("extra_instructions", ""),
        )
        return cls(project_root=root, deepseek=deepseek, wechat=wechat, skill=skill)

    def skill_name(self) -> str:
        if self.skill.name:
            return slugify(self.skill.name)
        return slugify(self.wechat.contact or "wechat-skill")

    def skill_output_path(self) -> Path:
        return self.project_root / self.skill.output_dir / self.skill_name() / "SKILL.md"
