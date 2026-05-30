"""Run EMOCA CLI in external env. Exports normalized manifest."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))


def _parse_args() -> tuple[Path, Path, str]:
    # Backward-compatible positional form
    if len(sys.argv) >= 3 and not any(a.startswith("--") for a in sys.argv[1:]):
        front = Path(sys.argv[1])
        out_dir = Path(sys.argv[2])
        model_arg = sys.argv[3].strip() if len(sys.argv) > 3 else ""
        return front, out_dir, model_arg

    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--model-path", default="")
    args = parser.parse_args()
    return Path(args.input), Path(args.out_dir), str(args.model_path or "").strip()


def _candidate_model_paths(model_arg: str) -> list[Path]:
    root = _REPO_ROOT
    candidates: list[Path] = []
    if model_arg:
        m = Path(model_arg)
        candidates.extend(
            [
                m,
                m / "EMOCA_v2_lr_mse_20",
                m / "EMOCA_v2_lr_mse_15",
                m / "EMOCA_v2_mp",
                m / "EMOCA_v2",
            ]
        )
    candidates.extend(
        [
            root / "models" / "EMOCA" / "EMOCA_v2_lr_mse_20",
            root / "models" / "EMOCA" / "EMOCA_v2_lr_mse_15",
            root / "models" / "EMOCA" / "EMOCA_v2_mp",
            root / "models" / "EMOCA" / "EMOCA_v2",
            root / "models" / "EMOCA" / "models" / "EMOCA_v2_lr_mse_20",
            root / "models" / "EMOCA" / "models" / "EMOCA_v2_lr_mse_15",
            root / "models" / "EMOCA" / "models" / "EMOCA_v2_mp",
            root / "models" / "EMOCA" / "models" / "EMOCA_v2",
            root / "models" / "EMOCA_v2_lr_mse_20",
            root / "models" / "EMOCA_v2_lr_mse_15",
            root / "models" / "EMOCA_v2_mp",
            root / "models" / "EMOCA_v2",
        ]
    )
    uniq: list[Path] = []
    seen: set[str] = set()
    for p in candidates:
        k = str(p.resolve()) if p.exists() else str(p)
        if k in seen:
            continue
        seen.add(k)
        uniq.append(p)
    return uniq


def _is_valid_model_dir(path: Path) -> bool:
    if not path.exists() or not path.is_dir():
        return False
    if not (path / "cfg.yaml").is_file():
        return False
    from worker.emoca_model import model_has_weights

    return model_has_weights(path)


def main() -> None:
    front, out_dir, model_arg = _parse_args()
    out_dir.mkdir(parents=True, exist_ok=True)

    candidates = _candidate_model_paths(model_arg)
    model_path = next((p for p in candidates if _is_valid_model_dir(p)), None)

    def fail(msg: str, code: int = 1) -> None:
        out_dir.joinpath("emoca_manifest.json").write_text(
            json.dumps({"ok": False, "error": msg}, ensure_ascii=False),
            encoding="utf-8",
        )
        print(json.dumps({"ok": False, "error": msg}))
        raise SystemExit(code)

    if model_path is None:
        fail(
            "EMOCA models missing. Set EMOCA_DIR to model folder with cfg.yaml and "
            "detail/coarse checkpoints (e.g. EMOCA_v2_lr_mse_20)"
        )

    cli = Path(__file__).resolve().parent / "emoca_infer_cli.py"
    if not cli.exists():
        fail("emoca_infer_cli.py missing")

    timeout_sec = 300
    stage = "auto"
    try:
        from api.config import settings

        timeout_sec = max(120, int(settings.emoca_timeout_sec))
        stage = (settings.emoca_model_stage or "auto").strip()
    except Exception:
        pass

    env = os.environ.copy()
    env["EMOCA_MODEL_STAGE"] = stage

    try:
        proc = subprocess.run(
            [
                sys.executable,
                str(cli),
                "--input",
                str(front),
                "--out-dir",
                str(out_dir),
                "--emoca-dir",
                str(model_path),
                "--stage",
                stage,
            ],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
            env=env,
            cwd=str(Path(__file__).resolve().parents[1]),
        )
    except subprocess.TimeoutExpired:
        fail(f"EMOCA timeout after {timeout_sec}s")

    if proc.returncode != 0:
        combined = (proc.stderr or "") + "\n" + (proc.stdout or "")
        tail = combined[-2000:] if len(combined) > 2000 else combined
        fail(f"EMOCA subprocess failed: {tail}")

    manifest_path = out_dir / "emoca_manifest.json"
    if not manifest_path.exists():
        fail("EMOCA manifest missing")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        fail("EMOCA manifest invalid JSON")
    if not manifest.get("ok"):
        fail(str(manifest.get("error") or "EMOCA failed"))

    # Backward compatible names consumed by head_reconstruct.py
    mesh = Path(manifest.get("mesh", ""))
    if not mesh.is_file():
        fail("EMOCA mesh missing in manifest")
    emoca_head = out_dir / "emoca_head.obj"
    if mesh.resolve() != emoca_head.resolve():
        emoca_head.write_bytes(mesh.read_bytes())

    tex_path = manifest.get("texture")
    if isinstance(tex_path, str) and Path(tex_path).is_file():
        t = Path(tex_path)
        out_tex = out_dir / "face_texture.jpg"
        out_tex.write_bytes(t.read_bytes())

    manifest["mesh"] = str(emoca_head)
    out_dir.joinpath("emoca_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(manifest, ensure_ascii=False))


if __name__ == "__main__":
    main()
