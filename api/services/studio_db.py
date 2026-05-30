"""Avatar Studio SQLite persistence."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from api.config import settings

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS conversations (
  id              TEXT PRIMARY KEY,
  title           TEXT NOT NULL DEFAULT '',
  channel         TEXT NOT NULL DEFAULT 'web',
  peer_id         TEXT,
  openclaw_session_key TEXT UNIQUE,
  avatar_glb_url  TEXT,
  avatar_status   TEXT NOT NULL DEFAULT 'none',
  voice_play_enabled INTEGER NOT NULL DEFAULT 1,
  created_at      TEXT NOT NULL,
  updated_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
  id              TEXT PRIMARY KEY,
  conversation_id TEXT NOT NULL REFERENCES conversations(id),
  role            TEXT NOT NULL,
  content         TEXT NOT NULL,
  channel         TEXT NOT NULL DEFAULT 'web',
  external_id     TEXT,
  audio_url       TEXT,
  performance_json TEXT,
  created_at      TEXT NOT NULL,
  UNIQUE(conversation_id, external_id)
);

CREATE INDEX IF NOT EXISTS idx_messages_conversation_created
  ON messages(conversation_id, created_at);

CREATE TABLE IF NOT EXISTS avatar_jobs (
  id              TEXT PRIMARY KEY,
  conversation_id TEXT NOT NULL REFERENCES conversations(id),
  status          TEXT NOT NULL DEFAULT 'queued',
  pipeline        TEXT NOT NULL DEFAULT 'photo_head_emoca',
  front_photo_path TEXT,
  head_glb_url    TEXT,
  thumb_url       TEXT,
  error_code      TEXT,
  created_at      TEXT NOT NULL,
  finished_at     TEXT
);

CREATE INDEX IF NOT EXISTS idx_avatar_jobs_conversation
  ON avatar_jobs(conversation_id, created_at DESC);

CREATE TABLE IF NOT EXISTS studio_meta (
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS voice_profiles (
  id              TEXT PRIMARY KEY,
  conversation_id TEXT NOT NULL UNIQUE REFERENCES conversations(id),
  backend         TEXT NOT NULL DEFAULT 'edge',
  state           TEXT NOT NULL DEFAULT 'pending',
  ref_audio_path  TEXT,
  speaker_id      TEXT,
  prompt_text     TEXT,
  error_code      TEXT,
  updated_at      TEXT NOT NULL
);
"""

PRIMARY_META_KEY = "primary_conversation_id"
PRIMARY_PLACEHOLDER_SESSION_KEY = "studio:primary"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _title_from_session_key(session_key: str) -> str:
    if "@im.wechat" in session_key:
        part = session_key.split("@im.wechat")[0]
        user = part.split(":")[-1] if ":" in part else part
        if user:
            return f"微信-{user[:12]}"
    tail = session_key.split(":")[-1]
    return tail[:32] if tail else "微信会话"


def db_path() -> Path:
    p = Path(settings.studio_db_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(str(db_path()), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def migrate() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA_SQL)
        msg_cols = {r["name"] for r in conn.execute("PRAGMA table_info(messages)").fetchall()}
        conv_cols = {
            r["name"]
            for r in conn.execute("PRAGMA table_info(conversations)").fetchall()
        }
        if "voice_play_enabled" not in conv_cols:
            conn.execute(
                "ALTER TABLE conversations ADD COLUMN voice_play_enabled INTEGER NOT NULL DEFAULT 1"
            )
            conn.execute(
                "UPDATE conversations SET voice_play_enabled = ? WHERE voice_play_enabled IS NULL",
                (1 if settings.voice_play_enabled_default else 0,),
            )
        if "media_url" not in msg_cols:
            conn.execute("ALTER TABLE messages ADD COLUMN media_url TEXT")
        if "tts_source" not in msg_cols:
            conn.execute("ALTER TABLE messages ADD COLUMN tts_source TEXT")
        vp_cols = {r["name"] for r in conn.execute("PRAGMA table_info(voice_profiles)").fetchall()}
        if "prompt_text" not in vp_cols:
            conn.execute("ALTER TABLE voice_profiles ADD COLUMN prompt_text TEXT")
    fail_stale_avatar_jobs(max_age_minutes=120)


def fail_stale_avatar_jobs(*, max_age_minutes: int = 120) -> int:
    """Mark avatar jobs stuck in running/queued as failed (e.g. after EMOCA timeout crash)."""
    from datetime import datetime, timedelta, timezone

    threshold = (datetime.now(timezone.utc) - timedelta(minutes=max_age_minutes)).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    now = utc_now()
    with connect() as conn:
        cur = conn.execute(
            """
            UPDATE avatar_jobs
            SET status = 'failed',
                error_code = COALESCE(error_code, 'JOB_STALE'),
                finished_at = ?
            WHERE status IN ('running', 'queued')
              AND created_at < ?
            """,
            (now, threshold),
        )
    return int(cur.rowcount)


def _get_meta(key: str) -> str | None:
    with connect() as conn:
        row = conn.execute("SELECT value FROM studio_meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def _set_meta(key: str, value: str) -> None:
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO studio_meta (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (key, value),
        )


def _is_wechat_session_key(session_key: str | None) -> bool:
    if not session_key:
        return False
    return "openclaw-weixin" in session_key or "@im.wechat" in session_key


def _select_primary_candidate(conversations: list[dict[str, Any]]) -> dict[str, Any]:
    def score(c: dict[str, Any]) -> tuple[int, str]:
        sk = c.get("openclaw_session_key") or ""
        ch = c.get("channel") or ""
        wechat = 2 if _is_wechat_session_key(sk) else 0
        if ch in ("wechat", "mixed"):
            wechat += 1
        return (wechat, c.get("updated_at") or "")

    return max(conversations, key=score)


def _consolidate_into(primary_id: str, other_id: str) -> None:
    if primary_id == other_id:
        return
    with connect() as conn:
        conn.execute(
            """
            DELETE FROM messages
            WHERE conversation_id = ?
              AND external_id IS NOT NULL
              AND external_id IN (
                SELECT external_id FROM messages
                WHERE conversation_id = ? AND external_id IS NOT NULL
              )
            """,
            (other_id, primary_id),
        )
        conn.execute(
            "UPDATE messages SET conversation_id = ? WHERE conversation_id = ?",
            (primary_id, other_id),
        )
        conn.execute(
            "UPDATE avatar_jobs SET conversation_id = ? WHERE conversation_id = ?",
            (primary_id, other_id),
        )
        conn.execute("DELETE FROM conversations WHERE id = ?", (other_id,))


def _consolidate_all_to_primary(primary_id: str) -> None:
    with connect() as conn:
        rows = conn.execute(
            "SELECT id FROM conversations WHERE id != ?",
            (primary_id,),
        ).fetchall()
    for row in rows:
        _consolidate_into(primary_id, row["id"])


def _list_conversations_raw(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM conversations ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_or_create_primary_conversation() -> dict[str, Any]:
    """Single Studio session: web + WeChat share one conversation and history."""
    migrate()
    primary_id = _get_meta(PRIMARY_META_KEY)
    if primary_id:
        conv = get_conversation(primary_id)
        if conv:
            return conv

    existing = _list_conversations_raw(limit=200)
    if existing:
        primary = _select_primary_candidate(existing)
        _set_meta(PRIMARY_META_KEY, primary["id"])
        _consolidate_all_to_primary(primary["id"])
        if primary.get("channel") != "mixed":
            update_conversation(primary["id"], channel="mixed")
        return get_conversation(primary["id"])  # type: ignore[return-value]

    cid = str(uuid.uuid4())
    now = utc_now()
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO conversations
              (id, title, channel, peer_id, openclaw_session_key, avatar_status, voice_play_enabled, created_at, updated_at)
            VALUES (?, ?, 'mixed', NULL, ?, 'none', ?, ?, ?)
            """,
            (
                cid,
                "对话",
                PRIMARY_PLACEHOLDER_SESSION_KEY,
                1 if settings.voice_play_enabled_default else 0,
                now,
                now,
            ),
        )
    _set_meta(PRIMARY_META_KEY, cid)
    return get_conversation(cid)  # type: ignore[return-value]


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    data = dict(row)
    if "voice_play_enabled" in data:
        data["voice_play_enabled"] = bool(data["voice_play_enabled"])
    return data


def create_conversation(
    *,
    title: str = "",
    channel: str = "web",
    peer_id: str | None = None,
    openclaw_session_key: str | None = None,
) -> dict[str, Any]:
    """Return the single primary conversation (no extra sessions)."""
    primary = get_or_create_primary_conversation()
    updates: dict[str, Any] = {}
    if title and title not in ("新对话", "网页对话", "对话"):
        updates["title"] = title
    if channel in ("wechat", "mixed"):
        updates["channel"] = "mixed"
    if peer_id:
        updates["peer_id"] = peer_id
    if openclaw_session_key and _is_wechat_session_key(openclaw_session_key):
        updates["openclaw_session_key"] = openclaw_session_key
    if updates:
        return update_conversation(primary["id"], **updates) or primary
    return primary


def get_conversation(conversation_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
    return row_to_dict(row)


def get_conversation_by_session_key(session_key: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM conversations WHERE openclaw_session_key = ?",
            (session_key,),
        ).fetchone()
    return row_to_dict(row)


def list_conversations(limit: int = 50) -> list[dict[str, Any]]:
    primary = get_or_create_primary_conversation()
    return [primary]


def update_conversation(conversation_id: str, **fields: Any) -> dict[str, Any] | None:
    allowed = {
        "title",
        "channel",
        "peer_id",
        "avatar_glb_url",
        "avatar_status",
        "openclaw_session_key",
        "voice_play_enabled",
    }
    updates = {k: v for k, v in fields.items() if k in allowed and v is not None}
    if "voice_play_enabled" in updates:
        updates["voice_play_enabled"] = 1 if bool(updates["voice_play_enabled"]) else 0
    if not updates:
        return get_conversation(conversation_id)
    updates["updated_at"] = utc_now()
    cols = ", ".join(f"{k} = ?" for k in updates)
    vals = list(updates.values()) + [conversation_id]
    with connect() as conn:
        conn.execute(f"UPDATE conversations SET {cols} WHERE id = ?", vals)
    return get_conversation(conversation_id)


def delete_conversation(conversation_id: str) -> bool:
    primary = get_or_create_primary_conversation()
    if conversation_id == primary["id"]:
        return False
    with connect() as conn:
        conn.execute("DELETE FROM messages WHERE conversation_id = ?", (conversation_id,))
        conn.execute("DELETE FROM avatar_jobs WHERE conversation_id = ?", (conversation_id,))
        cur = conn.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
    return cur.rowcount > 0


def ensure_conversation_for_session_key(
    openclaw_session_key: str,
    *,
    title: str | None = None,
    channel: str = "wechat",
    peer_id: str | None = None,
) -> dict[str, Any]:
    """Bind WeChat OpenClaw session to the single primary conversation."""
    primary = get_or_create_primary_conversation()
    pid = primary["id"]

    other = get_conversation_by_session_key(openclaw_session_key)
    if other and other["id"] != pid:
        _consolidate_into(pid, other["id"])

    updates: dict[str, Any] = {
        "openclaw_session_key": openclaw_session_key,
        "channel": "mixed",
    }
    display = title or _title_from_session_key(openclaw_session_key)
    if display and primary.get("title") in (None, "", "对话", "新对话", "网页对话"):
        updates["title"] = display
    peer = peer_id
    if not peer and "@im.wechat" in openclaw_session_key:
        peer = openclaw_session_key.split(":")[-1]
    if peer:
        updates["peer_id"] = peer
    return update_conversation(pid, **updates) or primary


def insert_message(
    *,
    conversation_id: str,
    role: str,
    content: str,
    channel: str = "web",
    external_id: str | None = None,
    media_url: str | None = None,
    audio_url: str | None = None,
    performance_json: dict[str, Any] | str | None = None,
) -> dict[str, Any] | None:
    mid = str(uuid.uuid4())
    now = utc_now()
    perf = performance_json
    if isinstance(perf, dict):
        perf = json.dumps(perf, ensure_ascii=False)
    with connect() as conn:
        if external_id:
            existing = conn.execute(
                "SELECT * FROM messages WHERE conversation_id = ? AND external_id = ?",
                (conversation_id, external_id),
            ).fetchone()
            if existing:
                return row_to_dict(existing)
        try:
            conn.execute(
                """
                INSERT INTO messages
                  (id, conversation_id, role, content, channel, external_id, media_url, audio_url, performance_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (mid, conversation_id, role, content, channel, external_id, media_url, audio_url, perf, now),
            )
        except sqlite3.IntegrityError:
            if external_id:
                row = conn.execute(
                    "SELECT * FROM messages WHERE conversation_id = ? AND external_id = ?",
                    (conversation_id, external_id),
                ).fetchone()
                return row_to_dict(row)
            return None
        conn.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ?",
            (now, conversation_id),
        )
    return get_message(mid)


def update_message_audio(message_id: str, audio_url: str, *, tts_source: str | None = None) -> None:
    with connect() as conn:
        if tts_source:
            conn.execute(
                "UPDATE messages SET audio_url = ?, tts_source = ? WHERE id = ?",
                (audio_url, tts_source, message_id),
            )
        else:
            conn.execute(
                "UPDATE messages SET audio_url = ? WHERE id = ?",
                (audio_url, message_id),
            )


def update_message_performance(
    message_id: str,
    performance_json: dict[str, Any],
    *,
    audio_url: str | None = None,
    tts_source: str | None = None,
) -> None:
    perf = json.dumps(performance_json, ensure_ascii=False)
    with connect() as conn:
        if audio_url is not None and tts_source is not None:
            conn.execute(
                """
                UPDATE messages
                SET performance_json = ?, audio_url = ?, tts_source = ?
                WHERE id = ?
                """,
                (perf, audio_url, tts_source, message_id),
            )
        elif audio_url is not None:
            conn.execute(
                "UPDATE messages SET performance_json = ?, audio_url = ? WHERE id = ?",
                (perf, audio_url, message_id),
            )
        else:
            conn.execute(
                "UPDATE messages SET performance_json = ? WHERE id = ?",
                (perf, message_id),
            )


def get_message(message_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM messages WHERE id = ?", (message_id,)).fetchone()
    msg = row_to_dict(row)
    if msg and msg.get("performance_json"):
        try:
            msg["performance_json"] = json.loads(msg["performance_json"])
        except json.JSONDecodeError:
            pass
    return msg


def list_messages(
    conversation_id: str,
    *,
    limit: int = 50,
    before: str | None = None,
) -> list[dict[str, Any]]:
    with connect() as conn:
        if before:
            rows = conn.execute(
                """
                SELECT * FROM (
                    SELECT rowid AS _rid, * FROM messages
                    WHERE conversation_id = ? AND created_at < ?
                    ORDER BY created_at DESC, rowid DESC
                    LIMIT ?
                ) t
                ORDER BY created_at ASC, _rid ASC
                """,
                (conversation_id, before, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM (
                    SELECT rowid AS _rid, * FROM messages
                    WHERE conversation_id = ?
                    ORDER BY created_at DESC, rowid DESC
                    LIMIT ?
                ) t
                ORDER BY created_at ASC, _rid ASC
                """,
                (conversation_id, limit),
            ).fetchall()
    out = []
    for r in rows:
        m = dict(r)
        m.pop("_rid", None)
        if m.get("performance_json"):
            try:
                m["performance_json"] = json.loads(m["performance_json"])
            except json.JSONDecodeError:
                pass
        out.append(m)
    return out


def create_avatar_job(
    conversation_id: str,
    *,
    front_photo_path: str,
    pipeline: str = "photo_head_emoca",
) -> dict[str, Any]:
    jid = str(uuid.uuid4())
    now = utc_now()
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO avatar_jobs
              (id, conversation_id, status, pipeline, front_photo_path, created_at)
            VALUES (?, ?, 'queued', ?, ?, ?)
            """,
            (jid, conversation_id, pipeline, front_photo_path, now),
        )
        conn.execute(
            "UPDATE conversations SET avatar_status = 'queued', updated_at = ? WHERE id = ?",
            (now, conversation_id),
        )
    return get_avatar_job(jid)  # type: ignore[return-value]


def get_avatar_job(job_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM avatar_jobs WHERE id = ?", (job_id,)).fetchone()
    return row_to_dict(row)


def update_avatar_job(job_id: str, **fields: Any) -> dict[str, Any] | None:
    allowed = {"status", "head_glb_url", "thumb_url", "error_code", "finished_at", "pipeline"}
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return get_avatar_job(job_id)
    cols = ", ".join(f"{k} = ?" for k in updates)
    vals = list(updates.values()) + [job_id]
    with connect() as conn:
        conn.execute(f"UPDATE avatar_jobs SET {cols} WHERE id = ?", vals)
    return get_avatar_job(job_id)


def conversation_dir(conversation_id: str) -> Path:
    d = settings.work_root_path / "conversations" / conversation_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def voice_ref_path(conversation_id: str, *, ext: str = ".wav") -> Path:
    safe_ext = ext if ext.startswith(".") else f".{ext}"
    return conversation_dir(conversation_id) / "input" / f"voice_ref{safe_ext}"


def voice_ref_url(conversation_id: str, *, ext: str = ".wav") -> str:
    safe_ext = ext if ext.startswith(".") else f".{ext}"
    return f"/files/conversations/{conversation_id}/input/voice_ref{safe_ext}"


def _default_voice_profile(conversation_id: str) -> dict[str, Any]:
    return {
        "conversation_id": conversation_id,
        "backend": settings.tts_backend,
        "state": "pending",
        "ref_audio_path": None,
        "speaker_id": None,
        "error_code": None,
        "updated_at": utc_now(),
    }


def get_voice_profile(conversation_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM voice_profiles WHERE conversation_id = ?",
            (conversation_id,),
        ).fetchone()
    return row_to_dict(row)


def _ref_audio_exists(ref_audio_path: str | None) -> bool:
    if not ref_audio_path:
        return False
    p = Path(ref_audio_path)
    if not p.is_absolute():
        p = settings.work_root_path / ref_audio_path
    return p.is_file() and p.stat().st_size >= 1024


def normalize_voice_profile(conversation_id: str) -> dict[str, Any] | None:
    profile = get_voice_profile(conversation_id)
    if profile is None:
        return None
    if profile.get("state") == "ready" and not _ref_audio_exists(profile.get("ref_audio_path")):
        return upsert_voice_profile(
            conversation_id,
            backend=profile.get("backend") or "gpt_sovits",
            state="failed",
            ref_audio_path=profile.get("ref_audio_path"),
            speaker_id=profile.get("speaker_id"),
            prompt_text=profile.get("prompt_text"),
            error_code="REF_AUDIO_MISSING",
        )
    return profile


def upsert_voice_profile(
    conversation_id: str,
    *,
    backend: str,
    state: str,
    ref_audio_path: str | None = None,
    speaker_id: str | None = None,
    prompt_text: str | None = None,
    error_code: str | None = None,
) -> dict[str, Any]:
    vid = str(uuid.uuid4())
    now = utc_now()
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO voice_profiles
              (id, conversation_id, backend, state, ref_audio_path, speaker_id, prompt_text, error_code, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(conversation_id) DO UPDATE SET
              backend = excluded.backend,
              state = excluded.state,
              ref_audio_path = excluded.ref_audio_path,
              speaker_id = excluded.speaker_id,
              prompt_text = COALESCE(excluded.prompt_text, voice_profiles.prompt_text),
              error_code = excluded.error_code,
              updated_at = excluded.updated_at
            """,
            (vid, conversation_id, backend, state, ref_audio_path, speaker_id, prompt_text, error_code, now),
        )
    return get_voice_profile(conversation_id) or _default_voice_profile(conversation_id)


def touch_voice_profile_error(conversation_id: str, *, error_code: str | None) -> None:
    """Record last synth error without demoting ready profile (transient failures)."""
    profile = get_voice_profile(conversation_id)
    if profile is None:
        return
    with connect() as conn:
        conn.execute(
            "UPDATE voice_profiles SET error_code = ?, updated_at = ? WHERE conversation_id = ?",
            (error_code, utc_now(), conversation_id),
        )

def head_glb_path(conversation_id: str) -> Path:
    return conversation_dir(conversation_id) / "head.glb"


def head_glb_url(conversation_id: str) -> str:
    return f"/files/conversations/{conversation_id}/head.glb"


if __name__ == "__main__":
    migrate()
    print(f"migrated {db_path()}")
