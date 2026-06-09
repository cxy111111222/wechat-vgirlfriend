"""Session store with file persistence under .work/sessions/ (multi-process safe)."""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from api.config import settings


@dataclass
class VersionRecord:
    version: int
    preview_url: str | None = None
    thumbnail_url: str | None = None
    glb_url: str | None = None
    blend_url: str | None = None
    triangle_count: int | None = None
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class SessionRecord:
    session_id: str
    status: str = "idle"
    current_version: int = 0
    versions: list[VersionRecord] = field(default_factory=list)
    scene_summary: dict[str, Any] | None = None
    scene_dsl: dict[str, Any] | None = None


class SessionStore:
    def __init__(self, root: Path | None = None) -> None:
        self._root = root or settings.sessions_dir
        self._root.mkdir(parents=True, exist_ok=True)
        self._sessions: dict[str, SessionRecord] = {}

    def _path(self, session_id: str) -> Path:
        return self._root / f"{session_id}.json"

    def _save(self, record: SessionRecord) -> None:
        data = asdict(record)
        self._path(record.session_id).write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        self._sessions[record.session_id] = record

    def _load(self, session_id: str) -> SessionRecord | None:
        path = self._path(session_id)
        if not path.exists():
            return self._sessions.get(session_id)
        raw = json.loads(path.read_text(encoding="utf-8"))
        versions = [VersionRecord(**v) for v in raw.get("versions", [])]
        record = SessionRecord(
            session_id=raw["session_id"],
            status=raw.get("status", "idle"),
            current_version=raw.get("current_version", 0),
            versions=versions,
            scene_summary=raw.get("scene_summary"),
            scene_dsl=raw.get("scene_dsl"),
        )
        self._sessions[session_id] = record
        return record

    def create(self) -> SessionRecord:
        session_id = str(uuid.uuid4())
        record = SessionRecord(session_id=session_id)
        self._save(record)
        return record

    def get(self, session_id: str) -> SessionRecord | None:
        if session_id in self._sessions:
            return self._sessions[session_id]
        return self._load(session_id)

    def update(self, record: SessionRecord) -> None:
        self._save(record)

    def next_version(self, session_id: str) -> int:
        record = self.get(session_id)
        if not record:
            return 1
        return record.current_version + 1

    def apply_job_result(
        self,
        session_id: str,
        version: int,
        *,
        status: str,
        preview_url: str | None = None,
        thumbnail_url: str | None = None,
        glb_url: str | None = None,
        blend_url: str | None = None,
        triangle_count: int | None = None,
        scene_summary: dict[str, Any] | None = None,
        error: str | None = None,
    ) -> SessionRecord | None:
        record = self.get(session_id)
        if not record:
            return None

        if status == "done":
            record.status = "done"
            record.current_version = version
            existing = {v.version for v in record.versions}
            if version not in existing:
                record.versions.append(
                    VersionRecord(
                        version=version,
                        preview_url=preview_url,
                        thumbnail_url=thumbnail_url,
                        glb_url=glb_url,
                        blend_url=blend_url,
                        triangle_count=triangle_count,
                    )
                )
            if scene_summary:
                record.scene_summary = scene_summary
        elif status == "failed":
            record.status = "failed"
        else:
            record.status = status

        self._save(record)
        return record


session_store = SessionStore()
