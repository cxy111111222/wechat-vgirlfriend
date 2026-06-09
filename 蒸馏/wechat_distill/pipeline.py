from __future__ import annotations

from pathlib import Path

from rich.console import Console

from wechat_distill.config import AppConfig
from wechat_distill.distill.deepseek import DeepSeekDistiller
from wechat_distill.extract import load_messages
from wechat_distill.process import build_style_profile, chunk_messages, filter_messages
from wechat_distill.skill import write_skill

console = Console()


def run_pipeline(cfg: AppConfig, source_file: Path | None = None) -> Path:
    contact = cfg.wechat.contact or "联系人"

    console.print("[bold]1/4[/bold] 加载聊天记录…")
    messages = load_messages(cfg, source_path=source_file)
    console.print(f"  共 {len(messages)} 条原始消息")

    console.print("[bold]2/4[/bold] 过滤与分块…")
    messages = filter_messages(messages)
    unknown_before_focus = sum(1 for m in messages if m.is_sender is None)
    if cfg.skill.focus == "me":
        # 严格模式：仅接受明确属于“我方”的消息
        messages = [m for m in messages if m.is_sender is True]
    elif cfg.skill.focus == "them":
        # 严格模式：仅接受明确属于“目标方”的消息
        messages = [m for m in messages if m.is_sender is False]
    if unknown_before_focus and cfg.skill.focus in {"me", "them"}:
        console.print(
            f"[yellow]  丢弃 {unknown_before_focus} 条发送方不确定消息（严格模式）[/yellow]"
        )
    if not messages:
        raise ValueError("过滤后没有可用文本消息")
    console.print(f"  保留 {len(messages)} 条 (focus={cfg.skill.focus})")
    style_profile = build_style_profile(messages)
    console.print(f"[dim]  风格画像: {style_profile.splitlines()[1] if style_profile else '无'}[/dim]")
    chunks = chunk_messages(messages, cfg.wechat.chunk_chars)
    console.print(f"  分为 {len(chunks)} 个片段")

    console.print("[bold]3/4[/bold] DeepSeek 蒸馏…")
    distiller = DeepSeekDistiller(cfg)
    skill_md = distiller.distill(contact, chunks, style_profile=style_profile)

    console.print("[bold]4/4[/bold] 写入 Skill…")
    out = cfg.skill_output_path()
    write_skill(skill_md, out, cfg.skill_name())
    console.print(f"[green]OK[/green] 已生成: {out}")
    return out
