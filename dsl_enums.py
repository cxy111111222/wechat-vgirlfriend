"""Scene DSL 白名单枚举（无第三方依赖，供 Blender 子进程与 orchestrator 共用）。"""

SPECIES = frozenset({
    "cherry_blossom",
    "rose",
    "lavender",
    "sunflower",
    "tulip",
})

PROP_KINDS = frozenset({
    "pine_tree",
    "broad_tree",
    "palm_tree",
    "bush",
    "rock",
    "boulder",
    "bench",
    "street_lamp",
    "pavilion",
    "fence",
    "grass_patch",
    "pond",
    "low_wall",
    "building_block",
    "path_marker",
})

ENVIRONMENT_PRESETS = frozenset({
    "spring_meadow_overcast",
    "summer_garden_bright",
    "autumn_path_warm",
    "winter_snow_soft",
    "forest_floor",
    "urban_plaza",
    "beach_sand",
    "courtyard_stone",
})

CURVE_PRESETS = frozenset({
    "gentle_s_curve",
    "straight_path",
    "river_bank",
})

ANIMATION_PRESETS = frozenset({
    "wind_sway_gentle",
    "wind_sway_strong",
    "bloom_open",
})

CAMERA_PRESETS = frozenset({
    "path_overview",
    "close_up_flower",
    "wide_establishing",
    "urban_corner",
    "forest_clearing",
})

OPERATIONS = frozenset({
    "spawn_flower",
    "spawn_prop",
    "place_asset",
    "add_environment",
    "update_environment",
    "add_curve",
    "add_animation",
    "add_particles",
    "set_camera",
    "remove",
})
