from __future__ import annotations

from pathlib import Path

from wechat_distill.config import AppConfig
from wechat_distill.models import ChatMessage


def use_wx4_backend(cfg: AppConfig) -> bool:
    """是否使用微信 4.x (xwechat_files) 数据源。"""
    backend = getattr(cfg.wechat, "backend", "auto")
    if backend == "wx4":
        return True
    if backend == "pywxdump":
        return False
    # auto: 优先 4.x
    if (Path.home() / "xwechat_files").exists():
        return True
    return bool(cfg.wechat.merge_db_path)


def list_contacts(cfg: AppConfig) -> list[dict]:
    if use_wx4_backend(cfg):
        from .wx4 import Wx4Store

        store = Wx4Store(_wx4_storage(cfg))
        return store.list_contacts()
    if cfg.wechat.merge_db_path:
        from .pywxdump_source import list_contacts_from_db

        return list_contacts_from_db(cfg)
    from .pywxdump_source import list_contacts_live

    return list_contacts_live(cfg)


def load_messages(cfg: AppConfig, source_path: Path | None = None) -> list[ChatMessage]:
    if source_path:
        from .file_source import load_from_file

        return load_from_file(source_path, cfg.wechat.max_messages)
    if use_wx4_backend(cfg):
        from .wx4 import Wx4Store

        if not cfg.wechat.contact:
            raise ValueError("请设置 wechat.contact（昵称、备注或 wxid）")
        store = Wx4Store(_wx4_storage(cfg))
        talker = store.resolve_talker(cfg.wechat.contact)
        return store.load_messages(
            talker,
            since_days=cfg.wechat.since_days,
            max_messages=cfg.wechat.max_messages,
            include_private=cfg.wechat.include_private,
            include_group=cfg.wechat.include_group,
        )
    if cfg.wechat.merge_db_path:
        from .pywxdump_source import load_from_db

        return load_from_db(cfg)
    from .pywxdump_source import load_live

    return load_live(cfg)


def _wx4_storage(cfg: AppConfig) -> Path | None:
    path = getattr(cfg.wechat, "xwechat_db_storage", "") or ""
    return Path(path) if path else None
