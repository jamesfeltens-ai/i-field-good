"""i-field-good: CST sweep results in Blender.

The numeric core (``core``, the ``i_field_good`` package from ``src/``) is copied
in by ``scripts/build_addon.py``; this add-on only adds Blender UI and drawing.
"""

import bpy

from . import operators, props, ui
from .plots import draw


def register() -> None:
    props.register()
    for cls in (*operators.classes, *ui.classes):
        bpy.utils.register_class(cls)
    operators.register()
    draw.register()


def unregister() -> None:
    draw.unregister()
    operators.unregister()
    for cls in reversed((*operators.classes, *ui.classes)):
        bpy.utils.unregister_class(cls)
    props.unregister()
