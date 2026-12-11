"""Scene properties: dataset, sweep selection, pinned runs, markers, plots.

Everything here is saved in the .blend. Loaded data lives in ``state``.
"""

from __future__ import annotations

import bpy
import numpy as np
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
from .core.plot import display_decimals, nearest_index

MAX_PINNED = 9  # matplotlib's tab10 minus C0, which the live run uses


def _redraw(self, context) -> None:
    state.redraw_plots()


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
    index: IntProperty(min=0, description="Index into the parameter's values", update=_redraw)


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
    return tuple(axis.index for axis in settings.axes)


# --- sweep sliders --------------------------------------------------------------
# One float slider per sweep parameter, ``IFG_Settings.sweep_<k>``. The slider range
# comes from the dataset, so these properties are (re)defined when a dataset loads.
# Reading gives the selected parameter value, writing snaps to the nearest value
# the sweep has and stores its index in ``axes[k].index``.


def slider_prop(k: int) -> str:
    return f"sweep_{k}"


def _axis_values(settings, k: int):
    data = state.loaded(settings)
    if data is None or k >= len(settings.axes):
        return None
    params = data.dataset.manifest.parameters
    return params[k].values if k < len(params) else None


def _make_get(k: int):
    def get(self):
        values = _axis_values(self, k)
        if values is None or len(values) == 0:
            return 0.0
        return float(values[min(self.axes[k].index, len(values) - 1)])

    return get


def _make_set(k: int, step: float):
    def set_(self, value):
        values = _axis_values(self, k)
        if values is None or len(values) == 0:
            return
        axis = self.axes[k]
        cur = min(axis.index, len(values) - 1)
        new = nearest_index(values, value)
        # a single step (arrow keys, Ctrl+wheel) smaller than the spacing still moves
        delta = value - float(values[cur])
        if new == cur and abs(delta) >= 0.99 * step:
            order = sorted(range(len(values)), key=lambda i: float(values[i]))
            pos = order.index(cur) + (1 if delta > 0 else -1)
            if 0 <= pos < len(order):
                new = order[pos]
        if new != axis.index:
            axis.index = new

    return set_


def _slider_sig(settings) -> tuple:
    data = state.loaded(settings)
    params = data.dataset.manifest.parameters if data is not None else []
    return tuple((p.name, tuple(float(v) for v in p.values)) for p in params)


def sliders_match(settings) -> bool:
    return state.rt.slider_sig == _slider_sig(settings)


def _define_sliders_timer():
    scene = bpy.context.scene
    if scene is not None and hasattr(scene, "ifg"):
        define_sliders(scene.ifg)
        state.redraw_plots()
    return None  # run once


def define_sliders_soon() -> None:
    """Define the sliders from a timer (for callers that run while Blender draws)."""
    if not bpy.app.timers.is_registered(_define_sliders_timer):
        bpy.app.timers.register(_define_sliders_timer, first_interval=0.0)


def define_sliders(settings) -> None:
    """Make ``sweep_<k>`` match the parameters of the loaded dataset (cheap if they do)."""
    sig = _slider_sig(settings)
    if state.rt.slider_sig == sig:
        return
    for k in range(state.rt.n_sliders):
        name = slider_prop(k)
        if hasattr(IFG_Settings, name):
            delattr(IFG_Settings, name)
    for k, (name, values) in enumerate(sig):
        arr = np.array(values)
        lo, hi = float(arr.min()), float(arr.max())
        gaps = np.diff(np.unique(arr))
        step = float(gaps.min()) if gaps.size else 1.0
        setattr(
            IFG_Settings,
            slider_prop(k),
            FloatProperty(
                name=name,
                description=f"{name}: snaps to the {len(values)} values of the sweep",
                min=lo,
                max=hi if hi > lo else lo + 1.0,
                precision=display_decimals(arr),
                step=int(min(100, max(1, round(step * 100)))),
                get=_make_get(k),
                set=_make_set(k, step),
            ),
        )
    state.rt.slider_sig = sig
    state.rt.n_sliders = len(sig)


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
        item.index = 0
    define_sliders(settings)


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
    if bpy.app.timers.is_registered(_define_sliders_timer):
        bpy.app.timers.unregister(_define_sliders_timer)
    for k in range(state.rt.n_sliders):
        if hasattr(IFG_Settings, slider_prop(k)):
            delattr(IFG_Settings, slider_prop(k))
    state.rt.slider_sig = None
    state.rt.n_sliders = 0
    del bpy.types.Scene.ifg
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
