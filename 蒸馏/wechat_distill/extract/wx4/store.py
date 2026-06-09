"""微信 4.x 本地数据目录：解密、联系人解析、消息读取。"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from wechat_distill.models import ChatMessage

from .crypto import decrypt_all_databases, find_db_keys


def default_db_storage() -> Path:
    base = Path.home() / "xwechat_files"
    if not base.exists():
        raise FileNotFoundError("未找到 ~/xwechat_files，请确认使用微信 4.x PC 版")
    candidates = sorted(
        [p for p in base.iterdir() if p.is_dir() and p.name.startswith("wxid_")],
        key=lambda p: (p / "db_storage" / "contact" / "contact.db").stat().st_size
        if (p / "db_storage" / "contact" / "contact.db").exists()
        else 0,
        reverse=True,
    )
    if not candidates:
        raise FileNotFoundError("xwechat_files 下没有 wxid_* 账号目录")
    return candidates[0] / "db_storage"


def talker_table_name(talker: str) -> str:
    return "Msg_" + hashlib.md5(talker.encode()).hexdigest()


def parse_group_content(raw: str) -> str:
    """群聊正文常为「wxid_xxx:\\n内容」或「昵称:\\n内容」。"""
    text = raw.strip()
    if ":\n" in text:
        head, body = text.split(":\n", 1)
        if body.strip():
            return body.strip()
    return text


def safe_decode(data) -> str:
    if data is None:
        return ""
    if isinstance(data, str):
        return data
    try:
        import zstandard

        if isinstance(data, bytes) and data[:4] == b"\x28\xb5\x2f\xfd":
            data = zstandard.ZstdDecompressor().decompress(
                data, max_output_size=50 * 1024 * 1024
            )
    except Exception:
        pass
    if isinstance(data, bytes):
        for enc in ("utf-8", "gbk"):
            try:
                return data.decode(enc)
            except UnicodeDecodeError:
                continue
        return data.hex()
    return str(data)


class Wx4Store:
    """封装单个微信 4.x 账号的 db_storage 与 decrypted 目录。"""

    def __init__(self, db_storage: Path | None = None):
        self.db_storage = Path(db_storage) if db_storage else default_db_storage()
        self.wx_root = self.db_storage.parent
        self.decrypted = self.wx_root / "decrypted"

    @property
    def contact_db(self) -> Path:
        p = self.decrypted / "contact" / "contact.decrypted.db"
        return p if p.exists() else self.decrypted / "contact" / "contact.db"

    @property
    def message_dbs(self) -> list[Path]:
        """仅聊天分库 message_0.db …，排除 fts / resource 等。"""
        pattern = re.compile(r"^message_\d+\.decrypted\.db$")
        dbs = sorted(
            p
            for p in self.decrypted.glob("message/message_*.decrypted.db")
            if pattern.match(p.name)
        )
        if dbs:
            return dbs
        pattern_plain = re.compile(r"^message_\d+\.db$")
        return sorted(
            p
            for p in self.decrypted.glob("message/message_*.db")
            if pattern_plain.match(p.name)
        )

    def ensure_decrypted(self, refresh: bool = False) -> int:
        marker = self.decrypted / "contact" / "contact.decrypted.db"
        if not refresh and marker.exists():
            return 0
        keys = find_db_keys(str(self.db_storage))
        if not keys:
            raise RuntimeError("未从内存中找到数据库密钥，请保持微信登录后重试")
        keys_file = self.wx_root / "all_keys.json"
        keys_file.write_text(json.dumps(keys, indent=2), encoding="utf-8")
        decrypt_all_databases(str(self.db_storage), keys, str(self.decrypted))
        return len(keys)

    def list_contacts(self, keyword: str = "") -> list[dict]:
        self.ensure_decrypted()
        conn = sqlite3.connect(self.contact_db)
        cur = conn.cursor()
        if keyword:
            q = f"%{keyword}%"
            cur.execute(
                "SELECT username, nick_name, remark, alias FROM contact "
                "WHERE nick_name LIKE ? OR remark LIKE ? OR alias LIKE ?",
                (q, q, q),
            )
        else:
            cur.execute("SELECT username, nick_name, remark, alias FROM contact")
        rows = [
            {
                "wxid": r[0],
                "nickname": r[1] or "",
                "remark": r[2] or "",
                "alias": r[3] or "",
            }
            for r in cur.fetchall()
        ]
        conn.close()
        rows.sort(key=lambda x: (x["remark"] or x["nickname"] or x["wxid"]))
        return rows

    def count_text_messages(self, wxid: str) -> int:
        table = talker_table_name(wxid)
        total = 0
        for db in self.message_dbs:
            conn = sqlite3.connect(db)
            cur = conn.cursor()
            cur.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
                (table,),
            )
            if cur.fetchone():
                cur.execute(f"SELECT COUNT(*) FROM {table} WHERE local_type=1")
                total += cur.fetchone()[0]
            conn.close()
        return total

    def resolve_talker(self, query: str) -> str:
        """按昵称/备注/wxid 匹配；多名同昵称时选文本消息最多者。"""
        q = query.strip()
        conn = sqlite3.connect(self.contact_db)
        cur = conn.cursor()
        like = f"%{q}%"
        cur.execute(
            "SELECT username, nick_name, remark, alias FROM contact "
            "WHERE nick_name LIKE ? OR remark LIKE ? OR alias LIKE ? OR username LIKE ?",
            (like, like, like, like),
        )
        rows = cur.fetchall()
        conn.close()
        if not rows:
            raise ValueError(f"未找到联系人: {query}")

        q_lower = q.lower()
        for username, nick, remark, alias in rows:
            for field in (nick, remark, alias):
                if field and field.lower() == q_lower:
                    return username
        if len(rows) == 1:
            return rows[0][0]
        return max(rows, key=lambda r: self.count_text_messages(r[0]))[0]

    def _load_name2id(self) -> dict[int, str]:
        cache: dict[int, str] = {}
        for db in self.message_dbs:
            conn = sqlite3.connect(db)
            cur = conn.cursor()
            try:
                cur.execute("SELECT rowid, user_name FROM Name2Id")
                for rowid, user_name in cur.fetchall():
                    cache[rowid] = user_name
            except sqlite3.OperationalError:
                pass
            conn.close()
        return cache

    def _group_display_names(self) -> dict[str, str]:
        """chatroom wxid -> 群昵称（备注优先）。"""
        conn = sqlite3.connect(self.contact_db)
        cur = conn.cursor()
        names: dict[str, str] = {}
        try:
            cur.execute(
                "SELECT username, nick_name, remark FROM contact "
                "WHERE username LIKE '%@chatroom'"
            )
            for username, nick, remark in cur.fetchall():
                names[username] = (remark or nick or username).strip()
        except sqlite3.OperationalError:
            pass
        cur.execute("SELECT username FROM chat_room")
        for (username,) in cur.fetchall():
            if username and username not in names:
                names[username] = username
        conn.close()
        return names

    def _list_chatrooms(self) -> list[str]:
        conn = sqlite3.connect(self.contact_db)
        cur = conn.cursor()
        cur.execute("SELECT username FROM chat_room")
        rooms = [r[0] for r in cur.fetchall() if r[0]]
        conn.close()
        return rooms

    def _load_private_messages(
        self, talker: str, start_ts: int
    ) -> list[ChatMessage]:
        table = talker_table_name(talker)
        out: list[ChatMessage] = []
        for db_path in self.message_dbs:
            conn = sqlite3.connect(db_path)
            cur = conn.cursor()
            cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
            if table not in {r[0] for r in cur.fetchall()}:
                conn.close()
                continue
            cur.execute(f"PRAGMA table_info({table})")
            cols = {c[1] for c in cur.fetchall()}
            time_col = "create_time" if "create_time" in cols else "createTime"
            cur.execute(
                f"SELECT {time_col}, message_content, real_sender_id, local_type, status "
                f"FROM {table} WHERE {time_col} >= ? ORDER BY {time_col} ASC",
                (start_ts,),
            )
            for create_time, content, sender_id, local_type, status in cur.fetchall():
                if local_type != 1:
                    continue
                text = safe_decode(content).strip()
                if len(text) < 2:
                    continue
                out.append(
                    ChatMessage(
                        talker=talker,
                        is_sender=status == 2,
                        content=text,
                        create_time=int(create_time or 0),
                        type_name="text",
                    )
                )
            conn.close()
        return out

    def _load_group_messages(
        self,
        sender_wxid: str,
        start_ts: int,
        group_names: dict[str, str],
    ) -> list[ChatMessage]:
        """扫描所有群聊表，提取指定 wxid 在群内发送的文本消息。"""
        out: list[ChatMessage] = []
        rooms = self._list_chatrooms()

        for db_path in self.message_dbs:
            conn = sqlite3.connect(db_path)
            cur = conn.cursor()
            try:
                cur.execute("SELECT rowid, user_name FROM Name2Id")
            except sqlite3.OperationalError:
                conn.close()
                continue
            sender_ids = {
                rowid for rowid, name in cur.fetchall() if name == sender_wxid
            }
            if not sender_ids:
                conn.close()
                continue

            placeholders = ",".join("?" * len(sender_ids))
            for room_id in rooms:
                table = talker_table_name(room_id)
                cur.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
                    (table,),
                )
                if not cur.fetchone():
                    continue
                cur.execute(f"PRAGMA table_info({table})")
                cols = {c[1] for c in cur.fetchall()}
                time_col = "create_time" if "create_time" in cols else "createTime"
                cur.execute(
                    f"SELECT {time_col}, message_content, local_type "
                    f"FROM {table} WHERE {time_col} >= ? AND local_type = 1 "
                    f"AND real_sender_id IN ({placeholders}) "
                    f"ORDER BY {time_col} ASC",
                    (start_ts, *sender_ids),
                )
                gname = group_names.get(room_id, room_id)
                for create_time, content, local_type in cur.fetchall():
                    raw = safe_decode(content).strip()
                    text = parse_group_content(raw)
                    if len(text) < 2:
                        continue
                    out.append(
                        ChatMessage(
                            talker=sender_wxid,
                            is_sender=False,
                            content=text,
                            create_time=int(create_time or 0),
                            type_name="text",
                            group_room=room_id,
                            group_name=gname,
                        )
                    )
            conn.close()
        return out

    def count_group_messages(self, sender_wxid: str) -> int:
        """该联系人在所有群内的文本消息条数（用于统计）。"""
        start_ts = 0
        return len(
            self._load_group_messages(
                sender_wxid, start_ts, self._group_display_names()
            )
        )

    def load_messages(
        self,
        talker: str,
        *,
        since_days: int = 0,
        max_messages: int = 8000,
        include_private: bool = True,
        include_group: bool = True,
    ) -> list[ChatMessage]:
        self.ensure_decrypted()
        start_ts = 0
        if since_days > 0:
            start_ts = int((datetime.now() - timedelta(days=since_days)).timestamp())

        out: list[ChatMessage] = []
        if include_private:
            out.extend(self._load_private_messages(talker, start_ts))
        if include_group:
            out.extend(
                self._load_group_messages(
                    talker, start_ts, self._group_display_names()
                )
            )

        out.sort(key=lambda m: m.create_time)
        if max_messages > 0 and len(out) > max_messages:
            out = out[-max_messages:]
        return out
