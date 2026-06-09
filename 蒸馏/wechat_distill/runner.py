"""对外统一入口：解密（如需）→ 导出 → 蒸馏。"""
from __future__ import annotations

from pathlib import Path

from rich.console import Console

from wechat_distill.config import AppConfig
from wechat_distill.extract.base import use_wx4_backend
from wechat_distill.extract.wx4 import Wx4Store
from wechat_distill.pipeline import run_pipeline

console = Console()


def init_databases(cfg: AppConfig, refresh: bool = False) -> dict[str, str]:
    """初始化本地数据库（微信 4.x 解密或 3.x pywxdump）。"""
    if use_wx4_backend(cfg):
        store = Wx4Store(_storage(cfg))
        n = store.ensure_decrypted(refresh=refresh)
        return {
            "backend": "wx4",
            "db_storage": str(store.db_storage),
            "decrypted": str(store.decrypted),
            "keys_decrypted": str(n),
        }
    from wechat_distill.extract.pywxdump_source import init_wechat_db

    paths = init_wechat_db(cfg)
    paths["backend"] = "pywxdump"
    return paths


def distill_contact(
    cfg: AppConfig,
    contact: str,
    *,
    refresh_db: bool = False,
    save_export: bool = True,
) -> Path:
    """对指定联系人执行完整蒸馏，返回 SKILL.md 路径。"""
    cfg.wechat.contact = contact
    if not cfg.skill.name:
        cfg.skill.name = contact

    if refresh_db:
        init_databases(cfg, refresh=True)

    source_file: Path | None = None

    if use_wx4_backend(cfg):
        store = Wx4Store(_storage(cfg))
        store.ensure_decrypted(refresh=False)
        talker = store.resolve_talker(contact)
        n_priv = store.count_text_messages(talker)
        n_group = (
            store.count_group_messages(talker) if cfg.wechat.include_group else 0
        )
        parts = [f"私聊 {n_priv} 条"]
        if cfg.wechat.include_group:
            parts.append(f"群聊 {n_group} 条")
        console.print(
            f"[dim]匹配 wxid: {talker}，{' + '.join(parts)}[/dim]"
        )
        n = n_priv + (n_group if cfg.wechat.include_group else 0)
        if n == 0:
            raise ValueError(f"联系人 {contact} 没有可蒸馏的文本消息")

        if save_export:
            import json

            from wechat_distill.extract.base import load_messages

            messages = load_messages(cfg)
            export_path = cfg.project_root / "data" / "exports" / f"{cfg.skill_name()}.json"
            export_path.parent.mkdir(parents=True, exist_ok=True)
            export_path.write_text(
                json.dumps(
                    [
                        {
                            "CreateTime": m.create_time,
                            "is_sender": m.is_sender,
                            "msg": m.content,
                            "type_name": m.type_name,
                        }
                        for m in messages
                    ],
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            source_file = export_path
            console.print(f"[dim]已缓存: {export_path}[/dim]")

    return run_pipeline(cfg, source_file=source_file)


def _storage(cfg: AppConfig) -> Path | None:
    path = getattr(cfg.wechat, "xwechat_db_storage", "") or ""
    return Path(path) if path else None
