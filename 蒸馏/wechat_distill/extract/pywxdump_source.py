from __future__ import annotations

import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from wechat_distill.config import AppConfig
from wechat_distill.models import ChatMessage

# 参与蒸馏的消息类型（文本为主）
TEXT_TYPES = {"", "text", "文本", "1"}


def _require_pywxdump():
    try:
        import pywxdump  # noqa: F401
    except ImportError as e:
        raise RuntimeError(
            "未安装 pywxdump。请运行: pip install -r requirements-wechat.txt\n"
            "并确保 Windows 微信 PC 版已登录。"
        ) from e


def _resolve_wxid(db, contact: str) -> str:
    """按昵称、备注或 wxid 匹配联系人。"""
    contact = contact.strip()
    users = db.get_user(word=contact)
    if not users:
        users = db.get_user(wxids=[contact])
    if not users:
        raise ValueError(f"未找到联系人: {contact}")
    if len(users) == 1:
        return next(iter(users))
    # 多个匹配时优先精确 wxid / 昵称
    for wxid, info in users.items():
        nick = (info.get("nickname") or info.get("NickName") or "").strip()
        remark = (info.get("remark") or info.get("Remark") or "").strip()
        if contact in (wxid, nick, remark):
            return wxid
    return next(iter(users))


def _db_handler(cfg: AppConfig):
    _require_pywxdump()
    from pywxdump.db import DBHandler

    if not cfg.wechat.merge_db_path:
        raise ValueError("merge_db_path 未配置，请先运行: wechat-distill init")
    path = Path(cfg.wechat.merge_db_path)
    if not path.exists():
        raise FileNotFoundError(f"数据库不存在: {path}")
    db_config = {"key": "xaoyaoo_741852963", "type": "sqlite", "path": str(path)}
    my_wxid = cfg.wechat.my_wxid or "我"
    return DBHandler(db_config, my_wxid)


def _since_timestamp(since_days: int) -> int | None:
    if since_days <= 0:
        return None
    dt = datetime.now() - timedelta(days=since_days)
    return int(dt.timestamp())


def _msg_to_chat(msg: dict, talker_wxid: str) -> ChatMessage | None:
    type_name = str(msg.get("type_name") or "")
    content = (msg.get("msg") or "").strip()
    if not content:
        return None
    if type_name and type_name not in TEXT_TYPES and "文本" not in type_name:
        # 跳过图片、语音等无文本内容
        if len(content) < 4:
            return None
    return ChatMessage(
        talker=talker_wxid,
        is_sender=_parse_is_sender(msg),
        content=content,
        create_time=int(msg.get("CreateTime") or 0),
        type_name=type_name,
    )


def _parse_is_sender(msg: dict) -> bool | None:
    raw = msg.get("is_sender")
    if raw is None:
        raw = msg.get("IsSender")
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


def _fetch_all_msgs(db, wxid: str, cfg: AppConfig) -> list[ChatMessage]:
    start_ts = _since_timestamp(cfg.wechat.since_days)
    page_size = 500
    start_index = 0
    out: list[ChatMessage] = []
    max_n = cfg.wechat.max_messages

    while len(out) < max_n:
        msgs, _users = db.get_msgs(
            wxids=wxid,
            start_index=start_index,
            page_size=page_size,
            start_createtime=start_ts,
        )
        if not msgs:
            break
        for m in msgs:
            cm = _msg_to_chat(m, wxid)
            if cm:
                out.append(cm)
        if len(msgs) < page_size:
            break
        start_index += page_size

    out.sort(key=lambda x: x.create_time)
    return out[:max_n]


def list_contacts_from_db(cfg: AppConfig) -> list[dict]:
    db = _db_handler(cfg)
    users = db.get_user()
    return _format_users(users)


def list_contacts_live(cfg: AppConfig) -> list[dict]:
    info = _get_wx_info()
    db = _open_db_from_info(info, cfg)
    users = db.get_user()
    return _format_users(users)


def _format_users(users: dict) -> list[dict]:
    rows = []
    for wxid, info in users.items():
        rows.append(
            {
                "wxid": wxid,
                "nickname": info.get("nickname") or info.get("NickName") or "",
                "remark": info.get("remark") or info.get("Remark") or "",
            }
        )
    rows.sort(key=lambda r: (r["remark"] or r["nickname"] or r["wxid"]))
    return rows


def _get_wx_info() -> dict[str, Any]:
    _require_pywxdump()
    from pywxdump import get_wx_info

    infos = get_wx_info()
    if not infos:
        raise RuntimeError(
            "无法读取微信信息。请确认 Windows 微信 PC 版已登录且正在运行。"
        )
    # 取第一个账号
    info = infos[0] if isinstance(infos, list) else infos
    return info


def init_wechat_db(cfg: AppConfig, out_dir: Path | None = None) -> dict[str, str]:
    """从运行中的微信解密并合并数据库，返回路径信息。"""
    _require_pywxdump()
    from pywxdump import decrypt_merge, get_wx_info

    info = _get_wx_info()
    wx_path = info.get("wx_dir") or info.get("wx_path") or ""
    key = info.get("key") or ""
    my_wxid = info.get("wxid") or info.get("wxid_") or ""

    if not wx_path or not key:
        raise RuntimeError(f"无法获取微信路径或密钥: {info}")

    base = out_dir or (cfg.project_root / "data" / "decrypted" / my_wxid)
    base.mkdir(parents=True, exist_ok=True)
    dest = base / "merge_all.db"

    code, merge_path = decrypt_merge(
        wx_path=wx_path,
        key=key,
        outpath=str(base),
        merge_save_path=str(dest),
    )
    if not code:
        raise RuntimeError(f"解密失败: {merge_path}")

    merge_path = Path(merge_path)
    if not merge_path.exists():
        raise RuntimeError(f"合并数据库未生成: {merge_path}")

    return {
        "merge_db_path": str(merge_path.resolve()),
        "my_wxid": my_wxid,
        "wx_path": wx_path,
    }


def _open_db_from_info(info: dict, cfg: AppConfig):
    from pywxdump import decrypt_merge
    from pywxdump.db import DBHandler

    wx_path = info.get("wx_dir") or info.get("wx_path") or ""
    key = info.get("key") or ""
    my_wxid = info.get("wxid") or cfg.wechat.my_wxid or "我"

    if cfg.wechat.merge_db_path and Path(cfg.wechat.merge_db_path).exists():
        db_config = {
            "key": "xaoyaoo_741852963",
            "type": "sqlite",
            "path": cfg.wechat.merge_db_path,
        }
        return DBHandler(db_config, my_wxid)

    out = cfg.project_root / "data" / "decrypted" / my_wxid
    out.mkdir(parents=True, exist_ok=True)
    code, merge_path = decrypt_merge(wx_path=wx_path, key=key, outpath=str(out))
    if not code:
        raise RuntimeError(f"解密失败: {merge_path}")
    db_config = {"key": "xaoyaoo_741852963", "type": "sqlite", "path": str(merge_path)}
    return DBHandler(db_config, my_wxid)


def load_from_db(cfg: AppConfig) -> list[ChatMessage]:
    if not cfg.wechat.contact:
        raise ValueError("请在 config.yaml 中设置 wechat.contact")
    db = _db_handler(cfg)
    wxid = _resolve_wxid(db, cfg.wechat.contact)
    return _fetch_all_msgs(db, wxid, cfg)


def load_live(cfg: AppConfig) -> list[ChatMessage]:
    if not cfg.wechat.contact:
        raise ValueError("请在 config.yaml 中设置 wechat.contact")
    info = _get_wx_info()
    db = _open_db_from_info(info, cfg)
    wxid = _resolve_wxid(db, cfg.wechat.contact)
    return _fetch_all_msgs(db, wxid, cfg)
