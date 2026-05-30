from __future__ import annotations

import os
import subprocess
from pathlib import Path

from api.config import settings


def replace_openclaw_persona(
    *,
    contact: str,
    deploy_skill_id: str = "weixin-human-chat",
    restart_gateway: bool = False,
) -> dict[str, str | int | bool]:
    root = Path(settings.wechat_distill_root)
    if not root.exists():
        raise FileNotFoundError(f"未找到蒸馏项目目录: {root}")

    args = [
        "run",
        "--contact",
        contact,
        "--deploy",
        "--deploy-skill-id",
        deploy_skill_id,
    ]
    if restart_gateway:
        args.append("--restart-gateway")

    attempts = _build_attempts(args)
    last = None
    for cmd in attempts:
        proc = subprocess.run(
            cmd,
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=_with_cli_path(),
        )
        last = (cmd, proc)
        if proc.returncode == 0:
            break
        combined = f"{proc.stdout}\n{proc.stderr}".lower()
        if "modulenotfounderror" in combined:
            continue
        if "no module named" in combined:
            continue
        break

    if last is None:
        raise RuntimeError("未找到可用的 wechat-distill 执行器")

    cmd, proc = last
    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    merged = "\n".join([x for x in [out, err] if x]).strip()

    return {
        "ok": proc.returncode == 0,
        "return_code": proc.returncode,
        "command": " ".join(cmd),
        "output": merged[-12000:],
    }


def _build_attempts(args: list[str]) -> list[list[str]]:
    attempts: list[list[str]] = []
    py = (settings.wechat_distill_python or "").strip()
    if py:
        attempts.append([py, "-m", "wechat_distill.cli", *args])
    attempts.append(["python", "-m", "wechat_distill.cli", *args])
    attempts.append(["wechat-distill", *args])
    # 去重（忽略大小写）
    dedup: list[list[str]] = []
    seen: set[str] = set()
    for cmd in attempts:
        key = " ".join(cmd).lower()
        if key in seen:
            continue
        seen.add(key)
        dedup.append(cmd)
    return dedup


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
