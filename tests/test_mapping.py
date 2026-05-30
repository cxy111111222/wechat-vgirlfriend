from orchestrator.mapping import guess_environment, guess_flower, guess_prop, guess_theme


def test_guess_flower_lavender():
    assert guess_flower("薰衣草田", "薰衣草田") == "lavender"


def test_guess_prop_pine():
    assert guess_prop("路边几棵松树") == "pine_tree"


def test_guess_environment_beach():
    assert guess_environment("海边沙滩") == "beach_sand"


def test_guess_theme_urban():
    assert guess_theme("城市街道") == "urban"
