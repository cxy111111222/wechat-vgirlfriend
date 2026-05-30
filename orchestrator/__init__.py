"""Scene DSL 编排：LLM → 规范化 → 校验。"""

__all__ = ["build_scene_dsl"]


def build_scene_dsl(*args, **kwargs):
    from orchestrator.pipeline import build_scene_dsl as _fn

    return _fn(*args, **kwargs)
