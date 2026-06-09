"""spawn_prop.kind / 关键词 → 资产库标签索引。"""

KIND_TO_TAGS: dict[str, list[str]] = {
    "rock": ["rock", "stone", "boulder"],
    "boulder": ["rock", "stone", "boulder"],
    "bush": ["shrub", "bush", "plant", "foliage"],
    "pine_tree": ["tree", "pine", "conifer", "stump"],
    "broad_tree": ["tree", "plant", "stump"],
    "palm_tree": ["palm", "tropical", "plant"],
    "bench": ["bench", "chair", "seat", "furniture"],
    "street_lamp": ["lamp", "light", "street", "security_light"],
    "pavilion": ["gazebo", "shelter", "roof"],
    "fence": ["fence", "gate", "wood"],
    "grass_patch": ["grass", "ground", "plant"],
    "pond": ["water", "pool"],
    "low_wall": ["wall", "stone", "brick"],
    "building_block": ["building", "house", "wall"],
    "path_marker": ["sign", "post", "marker"],
}

SPECIES_FLOWER_FALLBACK: dict[str, list[str]] = {
    "cherry_blossom": ["floral", "flower", "blossom", "plant"],
    "rose": ["floral", "flower", "rose", "plant"],
    "lavender": ["floral", "flower", "plant", "purple"],
    "sunflower": ["floral", "flower", "plant"],
    "tulip": ["floral", "flower", "plant"],
}
