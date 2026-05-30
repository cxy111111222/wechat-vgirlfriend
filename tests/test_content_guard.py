from orchestrator.content_guard import ensure_rich_content


def test_ensure_rich_content_fills_sparse_llm():
    sparse = [
        {"op": "add_environment", "preset": "summer_garden_bright"},
        {"op": "set_camera", "preset": "path_overview"},
    ]
    out = ensure_rich_content(sparse, "城市公园有长椅和樱花", "create", None)
    content = [o for o in out if o["op"] in ("spawn_flower", "spawn_prop", "place_asset", "add_curve")]
    assert len(content) >= 2
