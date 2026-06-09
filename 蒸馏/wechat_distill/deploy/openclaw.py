from __future__ import annotations

import re
import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

MEME_RULES_SECTION = """
## 表情包/图片发送规则（强制）

- 当用户表达「发表情包」「来个图」「斗图」「发张搞笑的」等意图时，必须实际发送图片，不能只文字描述。
- 发送方式：使用 `message` 工具，`action=send`，通过 `media` 传绝对路径图片文件。
- 用户说「来几张/多来点」时，至少发送 2-3 张，每张单独一次 `message` 调用。
- 默认先发一句短文字，再发图，最后用一句短追问收尾（如“这张行不行”）。
- 不要说“我是AI发不了图”；若某张发送失败，立刻换一张重试。

### 情绪 -> 表情包类型映射（必用）

- 开心/庆祝（关键词：`哈哈`、`牛`、`赢了`、`好耶`）：
  - 发送 `搞笑庆祝` / `可爱开心` 类型图，文案偏活泼。
- 安慰/心疼（关键词：`难受`、`委屈`、`崩溃`、`累`）：
  - 发送 `安慰陪伴` / `温柔抱抱` 类型图，文案偏短暖。
- 吐槽/无语（关键词：`离谱`、`逆天`、`无语`、`服了`）：
  - 发送 `吐槽反应` / `无语摊手` 类型图，文案偏调侃。
- 撒娇/亲密（关键词：`想你`、`抱抱`、`亲亲`、`宝`）：
  - 发送 `软萌撒娇` 类型图，文案偏亲近语气。
- 催促/推进（关键词：`快点`、`人呢`、`回我`、`搞快`）：
  - 发送 `催促提醒` / `敲门催更` 类型图，文案简短直接。

### 发送策略（拟真）

- 优先命中当前情绪的类型；如果不明确，默认 `可爱日常`。
- 同一轮不要连续发同构图：第二张换一个近邻类型（如 开心 -> 搞笑 -> 可爱）。
- 图文一致：文字语气要和图类型一致（安慰图不要配攻击性文案）。
- 多图时建议「1张主情绪 + 1张补充情绪」，更像真人临场反应。

### Media failed 兜底流程（必做）

1. 先做发送前预检：
   - 必须使用本机绝对路径（不要相对路径）。
   - 文件后缀为 `.jpg/.jpeg/.png`，且大小 > 10KB。
2. 若提示 `Media failed`：
   - 立刻重试另一张本地图（不要重复同一路径）。
   - 再执行 `prepare-images.ps1 -Count 1` 生成新图并发送。
   - 若本地仍失败，降级为 HTTPS 直链图发送一次。
3. 每次失败都要给用户一句短反馈（如“这张没发出去，我换一张～”），然后马上重发，不要停在文字说明。

推荐素材路径：
- `C:\\Users\\1\\.openclaw\\workspace\\media\\stock\\cat1.jpg`
- `C:\\Users\\1\\.openclaw\\workspace\\media\\stock\\cat2.jpg`
- `C:\\Users\\1\\.openclaw\\workspace\\media\\stock\\cat3.jpg`

准备素材脚本（可选）：
`powershell -ExecutionPolicy Bypass -File "C:\\Users\\1\\.openclaw\\workspace\\skills\\weixin-send-image\\scripts\\prepare-images.ps1" -Count 3`
"""


def deploy_skill_to_openclaw(
    source_skill: Path,
    *,
    target_skill_id: str = "weixin-human-chat",
    workspace_dir: Path | None = None,
    restart_gateway: bool = False,
) -> tuple[Path, Path | None]:
    """Copy generated SKILL.md into active OpenClaw workspace skill slot."""
    if not source_skill.exists():
        raise FileNotFoundError(f"未找到蒸馏结果: {source_skill}")

    ws = workspace_dir or (Path.home() / ".openclaw" / "workspace")
    target_dir = ws / "skills" / target_skill_id
    target_file = target_dir / "SKILL.md"

    target_dir.mkdir(parents=True, exist_ok=True)
    backup = _backup_existing(target_file)

    content = source_skill.read_text(encoding="utf-8")
    content = _rewrite_skill_name(content, target_skill_id)
    content = _ensure_meme_rules(content, target_skill_id)
    target_file.write_text(content, encoding="utf-8")

    _set_skill_enabled(target_skill_id)
    if restart_gateway:
        _restart_gateway()

    return target_file, backup


def _backup_existing(target_file: Path) -> Path | None:
    if not target_file.exists():
        return None
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = target_file.with_name(f"SKILL.{stamp}.bak.md")
    backup.write_text(target_file.read_text(encoding="utf-8"), encoding="utf-8")
    return backup


def _rewrite_skill_name(content: str, skill_id: str) -> str:
    text = content.lstrip()
    if text.startswith("---"):
        lines = text.splitlines()
        end_idx = None
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                end_idx = i
                break
        if end_idx is not None:
            header = lines[: end_idx + 1]
            body = lines[end_idx + 1 :]
            replaced = False
            for i, line in enumerate(header):
                if re.match(r"^\s*name\s*:", line):
                    header[i] = f"name: {skill_id}"
                    replaced = True
                    break
            if not replaced:
                header.insert(1, f"name: {skill_id}")
            return "\n".join(header + body).rstrip() + "\n"
    return f"---\nname: {skill_id}\ndisable-model-invocation: true\n---\n\n{content.rstrip()}\n"


def _ensure_meme_rules(content: str, skill_id: str) -> str:
    # weixin-human-chat 是微信主人格 skill，替换时强制保留发图能力
    if skill_id != "weixin-human-chat":
        return content
    if "表情包/图片发送规则（强制）" in content:
        return content
    return content.rstrip() + "\n\n" + MEME_RULES_SECTION.strip() + "\n"


def _set_skill_enabled(skill_id: str) -> None:
    exe = _openclaw_executable()
    cmd = [exe, "config", "set", f"skills.entries.{skill_id}.enabled", "true"]
    subprocess.run(
        cmd,
        check=False,
        capture_output=True,
        text=True,
        env=_with_cli_path(),
    )


def _restart_gateway() -> None:
    exe = _openclaw_executable()
    subprocess.run(
        [exe, "gateway", "restart"],
        check=False,
        capture_output=True,
        text=True,
        env=_with_cli_path(),
    )


def _openclaw_executable() -> str:
    for name in ("openclaw", "openclaw.cmd", "openclaw.exe"):
        path = shutil.which(name, path=_with_cli_path().get("PATH"))
        if path:
            return path
    raise FileNotFoundError("未找到 openclaw 命令，请确认已安装并加入 PATH")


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
