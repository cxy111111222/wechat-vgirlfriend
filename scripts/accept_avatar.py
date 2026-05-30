#!/usr/bin/env python3
"""Avatar Studio PRD acceptance (docs/AVATAR.md §5)."""

from __future__ import annotations

import json
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

API = "http://127.0.0.1:8000"
SOVITS = "http://127.0.0.1:9880"
OPENCLAW = "http://127.0.0.1:18789"


@dataclass
class Row:
    ac: str
    name: str
    status: str  # pass | fail | warn | manual
    detail: str = ""


def _run(cmd: list[str], timeout: int = 120) -> tuple[int, str]:
    p = subprocess.run(
        cmd,
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    out = (p.stdout or "") + (p.stderr or "")
    return p.returncode, out


def main() -> int:
    import httpx

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    rows: list[Row] = []
    fails = 0

    print("=== Avatar Studio 验收 (docs/AVATAR.md) ===\n")

    # Unit tests
    code, out = _run([sys.executable, "-m", "pytest", "tests", "-q", "--tb=no"])
    rows.append(Row("—", "单元测试 pytest", "pass" if code == 0 else "fail", out.strip()[-80:]))
    if code != 0:
        fails += 1

    # EMOCA verify (skip heavy smoke if ACCEPT_QUICK=1)
    import os

    if os.environ.get("ACCEPT_QUICK") == "1":
        from worker.head_reconstruct import emoca_ready

        emoca_ok = emoca_ready()
        rows.append(Row("—", "EMOCA ready", "pass" if emoca_ok else "fail", "ACCEPT_QUICK=1"))
        if not emoca_ok:
            fails += 1
    else:
        code, out = _run([sys.executable, "scripts/verify_emoca.py"], timeout=700)
        emoca_ok = code == 0 and "smoke test: OK" in out
        rows.append(
            Row("—", "EMOCA verify + smoke", "pass" if emoca_ok else "fail", out.splitlines()[-2:][0][:120] if out else ""),
        )
        if not emoca_ok:
            fails += 1

    # Voice verify
    code, out = _run([sys.executable, "scripts/verify_voice.py"], timeout=60)
    sovits_up = "service_ok\": true" in out or "service_ok': True" in out
    rows.append(
        Row(
            "AC-05",
            "GPT-SoVITS 服务",
            "pass" if sovits_up else "warn",
            "运行中" if sovits_up else "未启动 — edge 仍可兜底",
        )
    )

    api_up = False
    health: dict = {}
    try:
        with httpx.Client(timeout=10) as c:
            health = c.get(f"{API}/health").json()
        api_up = bool(health.get("ok"))
    except Exception as exc:
        rows.append(Row("—", "API :8000", "fail", str(exc)))
        fails += 1
        _print_report(rows, fails)
        return 1

    rows.append(
        Row(
            "—",
            "API /health",
            "pass",
            f"emoca_weights_ok={health.get('emoca_weights_ok')} tts={health.get('tts')}",
        )
    )

    # AC-04 web message
    conv_id = None
    try:
        with httpx.Client(timeout=90) as c:
            conv = c.get(f"{API}/api/v1/conversations/primary").json()
            conv_id = conv["id"]
            t0 = time.time()
            msg = c.post(
                f"{API}/api/v1/conversations/{conv_id}/messages",
                json={"content": "你好"},
            ).json()
            elapsed = time.time() - t0
            asst = msg.get("assistant_msg") or {}
            hist = c.get(f"{API}/api/v1/conversations/{conv_id}/messages").json()
            perf_row = None
            for m in reversed(hist.get("items", [])):
                if m.get("role") == "assistant":
                    perf_row = m.get("performance_json")
                    break
            ok_msg = bool(asst.get("content")) and len(hist.get("items", [])) >= 2
            rows.append(
                Row(
                    "AC-04",
                    "网页发消息 + 存库 + 回复",
                    "pass" if ok_msg else "fail",
                    f"{elapsed:.1f}s 助手:{(asst.get('content') or '')[:40]}",
                )
            )
            if not ok_msg:
                fails += 1
            rows.append(
                Row(
                    "FR-PERF",
                    "performance_json 落库",
                    "pass" if perf_row else "fail",
                    "有 performance_json" if perf_row else "缺失",
                )
            )
            if not perf_row:
                fails += 1
    except Exception as exc:
        rows.append(Row("AC-04", "网页发消息", "fail", str(exc)))
        fails += 1

    # AC-03 wechat ingest
    try:
        ext = f"wx_accept_{uuid.uuid4().hex[:8]}"
        body = {
            "openclaw_session_key": f"wechat:accept_{uuid.uuid4().hex[:8]}",
            "messages": [
                {"role": "user", "content": "你好", "channel": "wechat", "external_id": ext},
                {"role": "assistant", "content": "你好呀", "channel": "wechat"},
            ],
            "performance": {
                "version": "1.0",
                "utterance": {"text": "你好呀", "lang": "zh-CN"},
                "performance": {"emotion": "happy", "gestures": [{"clip": "nod", "at_ms": 0}]},
            },
        }
        with httpx.Client(timeout=30) as c:
            t0 = time.time()
            ing = c.post(f"{API}/hooks/openclaw/ingest", json=body).json()
            elapsed = time.time() - t0
            wx_ok = ing.get("ok") and ing.get("saved", 0) >= 2
            rows.append(
                Row(
                    "AC-03",
                    "微信 ingest + 表演",
                    "pass" if wx_ok and elapsed < 10 else ("warn" if wx_ok else "fail"),
                    f"{elapsed:.1f}s saved={ing.get('saved')}",
                )
            )
            if not wx_ok:
                fails += 1
    except Exception as exc:
        rows.append(Row("AC-03", "微信 ingest", "fail", str(exc)))
        fails += 1

    # AC-06 voice playback toggle
    if conv_id:
        try:
            with httpx.Client(timeout=15) as c:
                c.patch(
                    f"{API}/api/v1/conversations/{conv_id}/voice-playback",
                    json={"voice_play_enabled": False},
                )
                conv_a = c.get(f"{API}/api/v1/conversations/{conv_id}").json()
                c.patch(
                    f"{API}/api/v1/conversations/{conv_id}/voice-playback",
                    json={"voice_play_enabled": True},
                )
                conv_b = c.get(f"{API}/api/v1/conversations/{conv_id}").json()
                toggle_ok = conv_a.get("voice_play_enabled") is False and conv_b.get("voice_play_enabled") is True
                rows.append(
                    Row(
                        "AC-06",
                        "语音播放开关持久化",
                        "pass" if toggle_ok else "fail",
                        f"false→{conv_a.get('voice_play_enabled')} true→{conv_b.get('voice_play_enabled')}",
                    )
                )
                if not toggle_ok:
                    fails += 1
        except Exception as exc:
            rows.append(Row("AC-06", "播放开关", "fail", str(exc)))
            fails += 1

    # AC-01 avatar upload + job
    front = next((ROOT / ".work/conversations").rglob("front.jpg"), None)
    if front and conv_id:
        try:
            with httpx.Client(timeout=300) as c:
                t0 = time.time()
                with front.open("rb") as f:
                    r = c.post(
                        f"{API}/api/v1/conversations/{conv_id}/avatar-from-photo",
                        files={"front": ("front.jpg", f, "image/jpeg")},
                    )
                if r.status_code != 200:
                    rows.append(Row("AC-01", "上传头像", "fail", r.text[:200]))
                    fails += 1
                else:
                    job_id = r.json().get("job_id")
                    status = "running"
                    pipeline = ""
                    glb_size = 0
                    for _ in range(180):
                        j = c.get(f"{API}/api/v1/jobs/{job_id}").json()
                        status = j.get("status", "")
                        pipeline = j.get("pipeline") or pipeline
                        if status in ("done", "failed"):
                            break
                        time.sleep(1)
                    elapsed = time.time() - t0
                    if status == "done":
                        conv2 = c.get(f"{API}/api/v1/conversations/{conv_id}").json()
                        glb_url = conv2.get("avatar_glb_url") or ""
                        if glb_url:
                            gr = c.get(f"{API}{glb_url}")
                            glb_size = len(gr.content)
                        rows.append(
                            Row(
                                "AC-01",
                                "正面照 → head.glb",
                                "pass" if elapsed <= 120 and glb_size >= 450_000 else "warn",
                                f"{elapsed:.0f}s pipeline={pipeline} glb={glb_size//1024}KB",
                            )
                        )
                        rows.append(
                            Row(
                                "AC-08",
                                "head.glb 体积/完成",
                                "pass" if glb_size > 100_000 else "fail",
                                f"{glb_size} bytes",
                            )
                        )
                        if glb_size <= 100_000:
                            fails += 1
                    else:
                        rows.append(
                            Row(
                                "AC-01",
                                "头像 job",
                                "fail",
                                f"status={status} err={j.get('error_code')} {elapsed:.0f}s",
                            )
                        )
                        fails += 1
        except Exception as exc:
            rows.append(Row("AC-01", "头像上传", "fail", str(exc)))
            fails += 1
    else:
        rows.append(Row("AC-01", "头像上传", "warn", "无 front.jpg 或未建会话"))

    rows.append(
        Row(
            "AC-02",
            "正脸 4/5 像本人",
            "manual",
            "需人工在 /studio 旋转查看，非自动化项",
        )
    )
    rows.append(Row("AC-07", "多会话 UI", "warn", "API 支持；UI 默认 primary"))
    rows.append(Row("AC-05", "克隆音色试听", "manual" if not sovits_up else "warn", "需上传 voice_ref 后人工试听"))

    _print_report(rows, fails)
    report_path = ROOT / ".work" / "accept_report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps([r.__dict__ for r in rows], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\n报告已写入: {report_path}")
    return fails


def _print_report(rows: list[Row], fails: int) -> None:
    icons = {"pass": "[PASS]", "fail": "[FAIL]", "warn": "[WARN]", "manual": "[MANUAL]"}
    print("\n| AC | 项目 | 结果 | 说明 |")
    print("|----|------|------|------|")
    for r in rows:
        print(f"| {r.ac} | {r.name} | {icons.get(r.status, r.status)} {r.status} | {r.detail[:80]} |")
    print(f"\n自动化失败项: {fails}")
    if fails == 0:
        print("自动化验收通过。AC-02 请人工确认 likeness。")
    else:
        print("存在失败项，请根据上表排查。")


if __name__ == "__main__":
    raise SystemExit(main())
