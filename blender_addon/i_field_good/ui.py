"""Sidebar panels: 3D Viewport (dataset, sweep, overlays, markers, plots) and
Image Editor (settings of the plot shown there)."""

from __future__ import annotations

import bpy

from . import props, state

CATEGORY = "i-field-good"


def _plot_settings(layout, plot) -> None:
    col = layout.column(align=True)
    col.prop(plot, "sparam")
    col.prop(plot, "view")
    sub = col.row()
    sub.enabled = plot.view != "DB"
    sub.prop(plot, "unwrap")
    row = layout.row(align=True)
    row.prop(plot, "f_min_ghz")
    row.prop(plot, "f_max_ghz")


class IFG_PT_dataset(bpy.types.Panel):
    bl_label = "Dataset"
    bl_idname = "IFG_PT_dataset"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = CATEGORY

    def draw(self, context):
        settings = context.scene.ifg
        layout = self.layout
        layout.prop(settings, "dataset_path", text="")
        layout.operator("ifg.reload_dataset", icon="FILE_REFRESH")
        data = state.loaded(settings)
        if data is None:
            err = state.load_error(settings)
            if err:
                box = layout.box()
                box.alert = True
                for line in _wrap(err, 40):
                    box.label(text=line)
            return
        m = data.dataset.manifest
        cube = data.cube
        col = layout.column(align=True)
        col.label(text=f"{m.project}  ({m.solver.replace('_', ' ')})")
        shape = " x ".join(f"{p.name}:{len(p.values)}" for p in m.parameters)
        col.label(text=f"Sweep {shape}")
        col.label(text=f"Runs with data: {int(cube.available.sum())} of {len(m.runs)}")
        f = cube.freq_hz / 1e9
        col.label(text=f"{cube.n_ports} ports, {f[0]:g} to {f[-1]:g} GHz, {len(f)} points")


class IFG_PT_sweep(bpy.types.Panel):
    bl_label = "Sweep"
    bl_idname = "IFG_PT_sweep"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = CATEGORY

    @classmethod
    def poll(cls, context):
        return state.loaded(context.scene.ifg) is not None

    def draw(self, context):
        settings = context.scene.ifg
        layout = self.layout
        data = state.loaded(settings)
        params = data.dataset.manifest.parameters
        col = layout.column(align=True)
        ready = props.sliders_match(settings)
        if not ready:  # properties can't be defined while drawing: do it right after
            props.define_sliders_soon()
        for k, axis in enumerate(settings.axes):
            values = params[k].values if k < len(params) else ()
            if len(values) > 1 and ready:
                col.prop(settings, props.slider_prop(k), text=axis.name, slider=True)
            elif len(values):
                v = float(values[min(axis.index, len(values) - 1)])
                col.label(text=f"{axis.name}: {v:g}")
        layout.operator("ifg.pin_run", icon="PINNED")
        if settings.pinned:
            box = layout.box()
            for k, pin in enumerate(settings.pinned):
                row = box.row(align=True)
                row.prop(pin, "show", text="")
                row.label(text=f"C{pin.color}  {pin.label}")
                row.operator("ifg.unpin_run", text="", icon="X").index = k
            box.operator("ifg.clear_pins", icon="TRASH")


class IFG_PT_markers(bpy.types.Panel):
    bl_label = "Markers"
    bl_idname = "IFG_PT_markers"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = CATEGORY
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        settings = context.scene.ifg
        layout = self.layout
        layout.label(text="Click in a plot to add, right-click to remove")
        for k, m in enumerate(settings.markers):
            row = layout.row(align=True)
            row.prop(m, "freq_ghz", text=f"M{k + 1}")
            row.operator("ifg.remove_marker", text="", icon="X").index = k
        row = layout.row(align=True)
        row.prop(settings, "new_marker_ghz", text="")
        row.operator("ifg.add_marker", text="Add").freq_ghz = settings.new_marker_ghz
        if settings.markers:
            layout.operator("ifg.clear_markers", icon="TRASH")


class IFG_PT_plots(bpy.types.Panel):
    bl_label = "Plots"
    bl_idname = "IFG_PT_plots"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = CATEGORY

    def draw(self, context):
        settings = context.scene.ifg
        layout = self.layout
        row = layout.row(align=True)
        row.operator("ifg.new_plot_pane", text="Add S11", icon="GRAPH").sparam = "1_1"
        row.operator("ifg.new_plot_pane", text="Add S21", icon="GRAPH").sparam = "2_1"
        row = layout.row(align=True)
        row.operator_menu_enum("ifg.new_plot_pane", "sparam", text="Add Pane")
        row.operator_menu_enum("ifg.new_plot_window", "sparam", text="New Window")
        for plot in settings.plots:
            box = layout.box()
            head = box.row()
            head.label(text=plot.image.name if plot.image else f"Plot {plot.uid}", icon="GRAPH")
            head.operator("ifg.close_plot", text="", icon="X").uid = plot.uid
            _plot_settings(box, plot)


class IFG_PT_plot_here(bpy.types.Panel):
    bl_label = "Plot"
    bl_idname = "IFG_PT_plot_here"
    bl_space_type = "IMAGE_EDITOR"
    bl_region_type = "UI"
    bl_category = CATEGORY

    def draw(self, context):
        settings = context.scene.ifg
        layout = self.layout
        plot = props.plot_for_image(settings, context.space_data.image)
        if plot is None:
            layout.operator_menu_enum("ifg.show_plot_here", "sparam", text="Show Plot Here")
            return
        _plot_settings(layout, plot)
        layout.operator("ifg.close_plot", icon="X").uid = plot.uid


def _wrap(text: str, width: int) -> list[str]:
    words, lines, line = text.split(), [], ""
    for w in words:
        if line and len(line) + 1 + len(w) > width:
            lines.append(line)
            line = w
        else:
            line = f"{line} {w}".strip()
    return [*lines, line] if line else lines


classes = (IFG_PT_dataset, IFG_PT_sweep, IFG_PT_markers, IFG_PT_plots, IFG_PT_plot_here)
