#!/usr/bin/env python3
"""Verify EMOCA env, weights, and FLAME assets."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from api.config import settings
from worker.emoca_assets import flame_ready, install_hint, missing_asset_paths, resolve_assets_dir
from worker.head_reconstruct import emoca_ready, emoca_status


def main() -> int:
    print("=== EMOCA verify ===")
    print(json.dumps(emoca_status(), indent=2, ensure_ascii=False))
    assets = resolve_assets_dir()
    print(f"assets_dir: {assets}")
    missing = missing_asset_paths(assets)
    if missing:
        print(f"missing ({len(missing)}):", *missing[:8], sep="\n  ")
        print(install_hint())
    else:
        print("assets: OK")
    print(f"emoca_ready: {emoca_ready()}")
    py = (settings.emoca_python or "").strip()
    if not py:
        print("EMOCA_PYTHON not set in .env")
        return 1
    front = ROOT / ".work" / "conversations"
    sample = next(front.rglob("input/front.jpg"), None)
    if sample and flame_ready(assets):
        out = ROOT / ".work" / "_emoca_verify"
        out.mkdir(parents=True, exist_ok=True)
        model = settings.emoca_dir or str(ROOT / "models" / "EMOCA" / "EMOCA_v2_lr_mse_20")
        print(f"smoke test on {sample} ...")
        proc = subprocess.run(
            [py, str(ROOT / "worker" / "run_emoca_subprocess.py"), str(sample), str(out), model],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=max(300, settings.emoca_timeout_sec),
        )
        print(proc.stdout[-500:] if proc.stdout else "")
        manifest = out / "emoca_manifest.json"
        if manifest.exists():
            data = json.loads(manifest.read_text(encoding="utf-8"))
            if data.get("ok"):
                print("smoke test: OK")
                return 0 if emoca_ready() else 1
        if proc.returncode != 0:
            combined = (proc.stderr or "") + (proc.stdout or "")
            print(combined[-1500:] if combined else "no output")
            return proc.returncode
        print("smoke test: OK")
    elif not flame_ready(assets):
        return 2
    return 0 if emoca_ready() else 1


if __name__ == "__main__":
    raise SystemExit(main())
