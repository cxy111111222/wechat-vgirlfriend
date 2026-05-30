"""EMOCA weight discovery and stage selection."""

from __future__ import annotations

from pathlib import Path

_MIN_CKPT_BYTES = 1_000_000


def list_checkpoint_files(model_dir: Path, stage: str) -> list[Path]:
    ckpt_dir = model_dir / stage / "checkpoints"
    if not ckpt_dir.is_dir():
        return []
    return [
        p
        for p in ckpt_dir.rglob("*.ckpt")
        if p.is_file() and p.stat().st_size >= _MIN_CKPT_BYTES
    ]


def stage_has_weights(model_dir: Path, stage: str) -> bool:
    return bool(list_checkpoint_files(model_dir, stage))


def available_stages(model_dir: Path) -> list[str]:
    return [s for s in ("coarse", "detail") if stage_has_weights(model_dir, s)]


def model_has_weights(model_dir: Path) -> bool:
    return bool(available_stages(model_dir))


def resolve_emoca_stage(model_dir: Path, requested: str, device: str) -> str:
    """Pick coarse/detail; detail-only packages work on CPU (no missing coarse)."""
    req = (requested or "auto").strip().lower()
    has_coarse = stage_has_weights(model_dir, "coarse")
    has_detail = stage_has_weights(model_dir, "detail")

    if req in {"coarse", "detail"}:
        if stage_has_weights(model_dir, req):
            return req
        if req == "coarse" and has_detail:
            return "detail"
        if req == "detail" and has_coarse:
            return "coarse"
        return req

    if device == "cuda":
        if has_detail:
            return "detail"
        if has_coarse:
            return "coarse"
        return "detail"

    # CPU: prefer detail when only detail weights exist (common partial download)
    if has_detail and not has_coarse:
        return "detail"
    if has_coarse:
        return "coarse"
    if has_detail:
        return "detail"
    return "detail"
