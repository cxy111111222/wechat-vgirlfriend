"""EMOCA stage / checkpoint helpers."""

from pathlib import Path

from worker.emoca_model import (
    available_stages,
    model_has_weights,
    resolve_emoca_stage,
    stage_has_weights,
)


def _touch_ckpt(path: Path, size: int = 2_000_000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)


def test_detail_only_cpu_uses_detail(tmp_path: Path) -> None:
    model = tmp_path / "EMOCA_v2_lr_mse_20"
    _touch_ckpt(model / "detail" / "checkpoints" / "a.ckpt")
    assert available_stages(model) == ["detail"]
    assert resolve_emoca_stage(model, "auto", "cpu") == "detail"


def test_auto_cuda_prefers_detail(tmp_path: Path) -> None:
    model = tmp_path / "m"
    _touch_ckpt(model / "detail" / "checkpoints" / "d.ckpt")
    _touch_ckpt(model / "coarse" / "checkpoints" / "c.ckpt")
    assert set(available_stages(model)) == {"coarse", "detail"}
    assert resolve_emoca_stage(model, "auto", "cuda") == "detail"


def test_no_ckpt_not_ready(tmp_path: Path) -> None:
    model = tmp_path / "empty"
    (model / "detail" / "checkpoints").mkdir(parents=True)
    assert not stage_has_weights(model, "detail")
    assert not model_has_weights(model)
