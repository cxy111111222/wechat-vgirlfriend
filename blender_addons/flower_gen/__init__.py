bl_info = {
    "name": "Flower Gen",
    "author": "AI Flower Scene",
    "version": (0, 1, 0),
    "blender": (4, 2, 0),
    "location": "Geometry Node Editor",
    "description": "Procedural flower templates for Scene DSL",
    "category": "Object",
}


def register():
    from . import operators  # noqa: F401


def unregister():
    pass
