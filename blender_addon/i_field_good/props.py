"""Scene properties: dataset, sweep selection, pinned runs, markers, plots.

Everything here is saved in the .blend. Loaded data lives in ``state``.
"""

from __future__ import annotations

import bpy
from bpy.props import (
    BoolProperty,
    CollectionProperty,
    EnumProperty,
    FloatProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)

from . import state

MAX_PINNED = 9  # matplotlib's tab10 minus C0, which the live run uses


def _redraw(self, context) -> None:
    state.redraw_plots()


def _axis_value_items(self, context):
    data = state.loaded(context.scene.ifg)
    values = ()
    if data is not None:
        for p in data.dataset.manifest.parameters:
            if p.name == self.name:
                values = tuple(float(v) for v in p.values)
    key = ("axis", self.name, values)
    if key not in state.rt.enum_keep:
        state.rt.enum_keep[key] = [(str(k), f"{v:g}", "") for k, v in enumerate(values)] or [
            ("0", "-", "")
        ]
    return state.rt.enum_keep[key]


def sparam_items(self, context):
    data = state.loaded(context.scene.ifg) if context else None
    n = data.cube.n_ports if data is not None else 2
    key = ("sparam", n)
    if key not in state.rt.enum_keep:
        state.rt.enum_keep[key] = [
            (f"{i}_{j}", f"S{i}{j}", f"S{i}{j}: port {j} to port {i}")
            for i in range(1, n + 1)
            for j in range(1, n + 1)
        ]
    return state.rt.enum_keep[key]


def _on_dataset_path(self, context) -> None:
    state.forget(self)
    rebuild_selection(self)
    state.redraw_plots()


class IFG_AxisSelection(bpy.types.PropertyGroup):
    name: StringProperty()
    value: EnumProperty(name="Value", items=_axis_value_items, update=_redraw)


class IFG_PinnedRun(bpy.types.PropertyGroup):
    key: StringProperty(description="Sweep index, e.g. '0,2'")
    label: StringProperty()
    color: IntProperty(description="Slot in the colour cycle, kept for the pin's lifetime")
    show: BoolProperty(name="Show", default=True, update=_redraw)


class IFG_Marker(bpy.types.PropertyGroup):
    freq_ghz: FloatProperty(name="Frequency (GHz)", min=0.0, precision=4, update=_redraw)


class IFG_Plot(bpy.types.PropertyGroup):
    uid: IntProperty()
    image: PointerProperty(type=bpy.types.Image)
    sparam: EnumProperty(name="S-parameter", items=sparam_items, update=_redraw)
    view: EnumProperty(
        name="Show",
        items=[
            ("BOTH", "dB + phase", "Magnitude in dB above, phase below"),
            ("DB", "dB", "Magnitude in dB only"),
            ("PHASE", "Phase", "Phase only"),
        ],
        default="BOTH",
        update=_redraw,
    )
    unwrap: BoolProperty(
        name="Unwrap phase",
        description="Unwrap the phase along frequency instead of -180 to 180 degrees",
        default=False,
        update=_redraw,
    )
    f_min_ghz: FloatProperty(
        name="From (GHz)", description="0 = start of the data", min=0.0, update=_redraw
    )
    f_max_ghz: FloatProperty(
        name="To (GHz)", description="0 = end of the data", min=0.0, update=_redraw
    )

    @property
    def ports(self) -> tuple[int, int]:
        i, _, j = (self.sparam or "1_1").partition("_")
        return int(i), int(j)


class IFG_Settings(bpy.types.PropertyGroup):
    dataset_path: StringProperty(
        name="Dataset",
        description="Sweep dataset folder written by the CST macro (holds manifest.json)",
        subtype="DIR_PATH",
        update=_on_dataset_path,
    )
    axes: CollectionProperty(type=IFG_AxisSelection)
    pinned: CollectionProperty(type=IFG_PinnedRun)
    next_color: IntProperty(default=1)
    markers: CollectionProperty(type=IFG_Marker)
    new_marker_ghz: FloatProperty(name="Frequency (GHz)", min=0.0, precision=4)
    plots: CollectionProperty(type=IFG_Plot)
    next_uid: IntProperty(default=1)


def current_index(settings) -> tuple[int, ...]:
    out = []
    for axis in settings.axes:
        try:
            out.append(int(axis.value))
        except (TypeError, ValueError):
            out.append(0)
    return tuple(out)


def rebuild_selection(settings) -> None:
    """Reset the axis selectors and pins to match the loaded dataset."""
    settings.axes.clear()
    settings.pinned.clear()
    settings.next_color = 1
    data = state.loaded(settings)
    if data is None:
        return
    for p in data.dataset.manifest.parameters:
        item = settings.axes.add()
        item.name = p.name
        item.value = "0"


def plot_for_image(settings, image) -> IFG_Plot | None:
    if image is None:
        return None
    for plot in settings.plots:
        if plot.image == image:
            return plot
    return None


classes = (IFG_AxisSelection, IFG_PinnedRun, IFG_Marker, IFG_Plot, IFG_Settings)


def register() -> None:
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.ifg = PointerProperty(type=IFG_Settings)


def unregister() -> None:
    del bpy.types.Scene.ifg
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
