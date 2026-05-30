"""Quick EMOCA readiness check for Avatar Studio."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from api.config import settings
from worker.head_reconstruct import emoca_ready


def _check_python(path: str) -> tuple[bool, str]:
    p = Path(path)
    if not path or not p.is_file():
        return False, "EMOCA_PYTHON not set or file missing"
    try:
        proc = subprocess.run(
            [str(p), "-c", "import torch; print(torch.__version__)"],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
    except Exception as exc:
        return False, f"python launch failed: {exc}"
    if proc.returncode != 0:
        return False, (proc.stderr or proc.stdout or "torch import failed")[-200:]
    return True, proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else "ok"


def _candidate_paths() -> list[Path]:
    root = Path(__file__).resolve().parents[1]
    env_dir = (settings.emoca_dir or "").strip()
    out: list[Path] = []
    if env_dir:
        b = Path(env_dir)
        out.extend(
            [
                b,
                b / "EMOCA",
                b / "models",
                b / "EMOCA" / "models",
                b / "EMOCA_v2",
                b / "EMOCA_v2_mp",
                b / "EMOCA_v2_lr_mse_15",
                b / "EMOCA_v2_lr_mse_20",
            ]
        )
    out.extend(
        [
            root / "models" / "EMOCA" / "EMOCA_v2_lr_mse_20",
            root / "models" / "EMOCA" / "EMOCA_v2_lr_mse_15",
            root / "models" / "EMOCA" / "EMOCA_v2_mp",
            root / "models" / "EMOCA" / "EMOCA_v2",
            root / "models" / "EMOCA_v2",
            root / "models" / "EMOCA_v2_mp",
            root / "models" / "EMOCA_v2_lr_mse_15",
            root / "models" / "EMOCA_v2_lr_mse_20",
            root / "third_party" / "emoca" / "assets" / "EMOCA" / "models" / "EMOCA_v2",
            root / "third_party" / "emoca" / "assets" / "EMOCA" / "models" / "EMOCA_v2_mp",
            root / "third_party" / "emoca" / "assets" / "EMOCA" / "models" / "EMOCA_v2_lr_mse_20",
        ]
    )
    return out


def _is_model_dir(path: Path) -> bool:
    if not path.exists() or not path.is_dir():
        return False
    if not (path / "cfg.yaml").is_file():
        return False
    return (path / "detail" / "checkpoints").exists() or (path / "coarse" / "checkpoints").exists()


def main() -> int:
    py_ok, py_detail = _check_python(settings.emoca_python)
    existing = [str(p) for p in _candidate_paths() if p.exists()]
    model_dirs = [str(p) for p in _candidate_paths() if _is_model_dir(p)]
    payload = {
        "ok": bool(py_ok and emoca_ready()),
        "emoca_python": settings.emoca_python,
        "python_ok": py_ok,
        "python_detail": py_detail,
        "emoca_dir": settings.emoca_dir,
        "existing_model_paths": existing,
        "valid_model_dirs": model_dirs,
        "emoca_ready": emoca_ready(),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if payload["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
