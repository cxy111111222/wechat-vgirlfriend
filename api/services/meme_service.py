from __future__ import annotations

import os
import random
import re
import shutil
import subprocess
import uuid
from pathlib import Path

from api.services import studio_db


def is_meme_intent(text: str) -> bool:
    raw = (text or "").strip()
    t = raw.lower()
    keys = [
        "表情包",
        "斗图",
        "发图",
        "来个图",
        "来张图",
        "梗图",
        "meme",
        "gif",
        "可爱吗",
    ]
    if any(k in t for k in keys):
        return True
    # 泛化兜底：例如“给我发一张图”“来点图”
    return bool(re.search(r"(发|来|给).{0,4}(图|照片|图片)", raw))


def detect_emotion(text: str) -> str:
    t = (text or "").lower()
    if any(k in t for k in ["哈哈", "好耶", "牛", "赢了", "开心", "可爱"]):
        return "happy"
    if any(k in t for k in ["难受", "委屈", "崩溃", "累", "心疼"]):
        return "comfort"
    if any(k in t for k in ["离谱", "逆天", "无语", "服了"]):
        return "complain"
    if any(k in t for k in ["快点", "人呢", "回我", "搞快"]):
        return "urge"
    return "default"


def pick_caption(emotion: str, has_media: bool) -> str:
    if not has_media:
        return "这张发不出去，我再换一张给你~"
    pool = {
        "happy": ["给你来一张开心的~", "这张是不是很可爱🥰", "哈哈这张很有感觉~"],
        "comfort": ["抱抱你，这张给你~", "给你一张温柔点的~", "别难受啦，看这个~"],
        "complain": ["这张吐槽味够不够😂", "来，离谱专用表情包~", "这张很适合你刚刚那句~"],
        "urge": ["先来一张催更版的~", "这张就是催你回我的😼", "快看这张，够直接吧~"],
        "default": ["先给你发一张~", "来啦，这张你看看~", "给你找了一张，喜欢不~"],
    }
    return random.choice(pool.get(emotion, pool["default"]))


def prepare_meme_media(conversation_id: str) -> str | None:
    src = _pick_local_image()
    if not src:
        src = _prepare_image_by_script()
    if not src or not src.exists():
        return None
    if src.stat().st_size <= 10 * 1024:
        return None
    return _stage_for_web(conversation_id, src)


def _pick_local_image() -> Path | None:
    base = Path.home() / ".openclaw" / "workspace" / "media"
    candidates: list[Path] = []
    for folder in (base / "stock", base / "out"):
        if folder.exists():
            candidates.extend(
                [p for p in folder.glob("*") if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"}]
            )
    candidates = [p for p in candidates if p.stat().st_size > 10 * 1024]
    if not candidates:
        return None
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return random.choice(candidates[: min(8, len(candidates))])


def _prepare_image_by_script() -> Path | None:
    script = Path.home() / ".openclaw" / "workspace" / "skills" / "weixin-send-image" / "scripts" / "prepare-images.ps1"
    if not script.exists():
        return None
    cmd = [
        "powershell",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(script),
        "-Count",
        "1",
    ]
    env = _with_cli_path()
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    if proc.returncode != 0:
        return None
    for line in (proc.stdout or "").splitlines():
        p = Path(line.strip())
        if p.exists() and p.is_file():
            return p
    return None


def _stage_for_web(conversation_id: str, src: Path) -> str:
    dst_dir = studio_db.conversation_dir(conversation_id) / "memes"
    dst_dir.mkdir(parents=True, exist_ok=True)
    ext = src.suffix.lower() or ".jpg"
    dst = dst_dir / f"meme-{uuid.uuid4().hex[:10]}{ext}"
    shutil.copyfile(src, dst)
    return f"/files/conversations/{conversation_id}/memes/{dst.name}"


def _with_cli_path() -> dict[str, str]:
    env = os.environ.copy()
    parts = [env.get("PATH", "")]
    appdata = env.get("APPDATA")
    if appdata:
        parts.insert(0, str(Path(appdata) / "npm"))
    program_files = env.get("ProgramFiles", r"C:\Program Files")
    parts.insert(0, str(Path(program_files) / "nodejs"))
    env["PATH"] = os.pathsep.join(p for p in parts if p)
    return env
