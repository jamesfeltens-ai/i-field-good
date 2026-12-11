"""Dataset reload, pinned (overlaid) runs and frequency markers."""

from __future__ import annotations

import bpy
from bpy.props import FloatProperty, IntProperty

from .. import props, state
from ..core.plot import run_label
from ..core.sparams import nearest_freq_index


class IFG_OT_reload_dataset(bpy.types.Operator):
    """Read the dataset folder again (e.g. after the CST sweep added runs)"""

    bl_idname = "ifg.reload_dataset"
    bl_label = "Reload Dataset"

    def execute(self, context):
        settings = context.scene.ifg
        keep = props.current_index(settings)
        pins = [(p.key, p.label, p.color, p.show) for p in settings.pinned]
        next_color = settings.next_color
        state.forget(settings)
        props.rebuild_selection(settings)
        data = state.loaded(settings)
        if data is None:
            self.report({"ERROR"}, state.load_error(settings) or "No dataset folder set")
            return {"CANCELLED"}
        # keep the selection and pins if they still fit the sweep
        if len(keep) == len(settings.axes) and all(
            k < n for k, n in zip(keep, data.dataset.shape, strict=True)
        ):
            for axis, k in zip(settings.axes, keep, strict=True):
                axis.value = str(k)
            for key, label, color, show in pins:
                pin = settings.pinned.add()
                pin.key, pin.label, pin.color, pin.show = key, label, color, show
            settings.next_color = next_color
        n_done = int(data.cube.available.sum())
        self.report({"INFO"}, f"{n_done} of {len(data.dataset.runs)} runs with S-parameters")
        state.redraw_plots()
        return {"FINISHED"}


class IFG_OT_pin_run(bpy.types.Operator):
    """Keep the selected run in all plots, so you can compare it with other runs"""

    bl_idname = "ifg.pin_run"
    bl_label = "Pin Selected Run"

    @classmethod
    def poll(cls, context):
        return state.loaded(context.scene.ifg) is not None

    def execute(self, context):
        settings = context.scene.ifg
        data = state.loaded(settings)
        index = props.current_index(settings)
        key = ",".join(map(str, index))
        if any(p.key == key for p in settings.pinned):
            self.report({"INFO"}, "Run is already pinned")
            return {"CANCELLED"}
        if len(settings.pinned) >= props.MAX_PINNED:
            self.report({"WARNING"}, f"At most {props.MAX_PINNED} pinned runs")
            return {"CANCELLED"}
        params = data.dataset.manifest.parameters
        pin = settings.pinned.add()
        pin.key = key
        pin.label = run_label(
            [p.name for p in params],
            [float(p.values[k]) for p, k in zip(params, index, strict=True)],
        )
        used = {p.color for p in settings.pinned if p != pin}
        # next free slot of C1..C9; a pin keeps its colour until it is removed
        slot = settings.next_color
        for _ in range(props.MAX_PINNED):
            if slot not in used:
                break
            slot = slot % props.MAX_PINNED + 1
        pin.color = slot
        settings.next_color = slot % props.MAX_PINNED + 1
        state.redraw_plots()
        return {"FINISHED"}


class IFG_OT_unpin_run(bpy.types.Operator):
    """Remove this run from the plots"""

    bl_idname = "ifg.unpin_run"
    bl_label = "Unpin Run"
    index: IntProperty()

    def execute(self, context):
        context.scene.ifg.pinned.remove(self.index)
        state.redraw_plots()
        return {"FINISHED"}


class IFG_OT_clear_pins(bpy.types.Operator):
    """Remove all pinned runs"""

    bl_idname = "ifg.clear_pins"
    bl_label = "Clear Pinned Runs"

    def execute(self, context):
        context.scene.ifg.pinned.clear()
        context.scene.ifg.next_color = 1
        state.redraw_plots()
        return {"FINISHED"}


def snap_to_sample(settings, f_ghz: float) -> float:
    data = state.loaded(settings)
    if data is None:
        return f_ghz
    freq = data.cube.freq_hz / 1e9
    return float(freq[nearest_freq_index(freq, f_ghz)])


def add_marker(settings, f_ghz: float) -> None:
    m = settings.markers.add()
    m.freq_ghz = snap_to_sample(settings, f_ghz)


class IFG_OT_add_marker(bpy.types.Operator):
    """Add a frequency marker (snapped to the nearest frequency point). Tip: click in a plot"""

    bl_idname = "ifg.add_marker"
    bl_label = "Add Marker"
    freq_ghz: FloatProperty(name="Frequency (GHz)", min=0.0)

    def execute(self, context):
        add_marker(context.scene.ifg, self.freq_ghz)
        state.redraw_plots()
        return {"FINISHED"}


class IFG_OT_remove_marker(bpy.types.Operator):
    """Remove this marker"""

    bl_idname = "ifg.remove_marker"
    bl_label = "Remove Marker"
    index: IntProperty()

    def execute(self, context):
        context.scene.ifg.markers.remove(self.index)
        state.redraw_plots()
        return {"FINISHED"}


class IFG_OT_clear_markers(bpy.types.Operator):
    """Remove all markers"""

    bl_idname = "ifg.clear_markers"
    bl_label = "Clear Markers"

    def execute(self, context):
        context.scene.ifg.markers.clear()
        state.redraw_plots()
        return {"FINISHED"}


classes = (
    IFG_OT_reload_dataset,
    IFG_OT_pin_run,
    IFG_OT_unpin_run,
    IFG_OT_clear_pins,
    IFG_OT_add_marker,
    IFG_OT_remove_marker,
    IFG_OT_clear_markers,
)
