"""Plot panes and windows: create, show in an area, close, and mouse interaction.

A plot is bound to an area through a small placeholder image: the Image Editor
showing that image draws the plot. This survives saving and reopening the file.
"""

from __future__ import annotations

import bpy
from bpy.app.handlers import persistent
from bpy.props import EnumProperty, IntProperty

from .. import props, state
from .sweep import add_marker

MARKER_PICK_PX = 8.0


def _new_plot(settings, sparam: str):
    plot = settings.plots.add()
    plot.uid = settings.next_uid
    settings.next_uid += 1
    i, _, j = sparam.partition("_")
    img = bpy.data.images.new(f"S{i}{j} plot {plot.uid}", 4, 4, alpha=True)
    img.generated_color = (1.0, 1.0, 1.0, 1.0)
    plot.image = img
    plot.sparam = sparam
    return plot


def _plot_areas(window):
    settings = window.scene.ifg
    for area in window.screen.areas:
        if area.type == "IMAGE_EDITOR":
            space = area.spaces.active
            plot = props.plot_for_image(settings, space.image)
            if plot is not None:
                region = next((r for r in area.regions if r.type == "WINDOW"), None)
                if region is not None:
                    yield area, region, plot


def ensure_interaction(window) -> None:
    """Start the mouse-interaction operator in ``window`` unless it already runs."""
    if window.as_pointer() in state.rt.interact_windows:
        return
    for area, region, _plot in _plot_areas(window):
        with bpy.context.temp_override(window=window, area=area, region=region):
            bpy.ops.ifg.plot_interact("INVOKE_DEFAULT")
        return


def _window_region(area):
    return next((r for r in area.regions if r.type == "WINDOW"), None)


def _split(context, area, direction: str, factor: float):
    """Split ``area`` and return the new area, or None if Blender refused."""
    screen = context.window.screen
    before = {a.as_pointer() for a in screen.areas}
    with context.temp_override(
        window=context.window, screen=screen, area=area, region=_window_region(area)
    ):
        bpy.ops.screen.area_split(direction=direction, factor=factor)
    return next((a for a in screen.areas if a.as_pointer() not in before), None)


class IFG_OT_new_plot_pane(bpy.types.Operator):
    """Add an S-parameter plot as a pane of this window: the first one to the right
    of the 3D Viewport, further ones stacked below the last plot"""

    bl_idname = "ifg.new_plot_pane"
    bl_label = "New Plot Pane"
    sparam: EnumProperty(name="S-parameter", items=props.sparam_items)

    @classmethod
    def poll(cls, context):
        return context.window is not None

    def execute(self, context):
        window = context.window
        plots = list(_plot_areas(window))
        if plots:
            # split the lowest plot pane; with factor 0.5 the new area is the bottom half
            target = min((a for a, _r, _p in plots), key=lambda a: a.y)
            direction, factor = "HORIZONTAL", 0.5
        else:
            views = [a for a in window.screen.areas if a.type == "VIEW_3D"]
            if context.area is not None and context.area.type == "VIEW_3D":
                target = context.area
            elif views:
                target = max(views, key=lambda a: a.width * a.height)
            else:
                target = max(window.screen.areas, key=lambda a: a.width * a.height)
            # factor > 0.5 puts the new area on the right, (1 - factor) of the width
            direction, factor = "VERTICAL", 0.6
        try:
            area = _split(context, target, direction, factor)
        except RuntimeError as exc:
            area = None
            self.report({"WARNING"}, str(exc))
        if area is None:
            self.report({"WARNING"}, "The area is too small to split; try a new window instead")
            return {"CANCELLED"}
        plot = _new_plot(context.scene.ifg, self.sparam)
        area.type = "IMAGE_EDITOR"
        space = area.spaces.active
        space.image = plot.image
        space.show_region_toolbar = False
        space.show_region_tool_header = False
        ensure_interaction(window)
        state.redraw_plots()
        return {"FINISHED"}


class IFG_OT_new_plot_window(bpy.types.Operator):
    """Open a new window with an S-parameter plot"""

    bl_idname = "ifg.new_plot_window"
    bl_label = "New Plot Window"
    sparam: EnumProperty(name="S-parameter", items=props.sparam_items)

    def execute(self, context):
        settings = context.scene.ifg
        plot = _new_plot(settings, self.sparam)
        wm = context.window_manager
        before = {w.as_pointer() for w in wm.windows}
        src = context.area or context.window.screen.areas[0]
        region = next((r for r in src.regions if r.type == "WINDOW"), None)
        try:
            with context.temp_override(window=context.window, area=src, region=region):
                bpy.ops.screen.area_dupli("INVOKE_DEFAULT")
        except RuntimeError as exc:
            self.report({"WARNING"}, f"Could not open a window ({exc}); use 'Show Plot Here'")
            return {"FINISHED"}
        new = [w for w in wm.windows if w.as_pointer() not in before]
        if not new:
            self.report(
                {"WARNING"}, "No new window opened; use 'Show Plot Here' in an Image Editor"
            )
            return {"FINISHED"}
        win = new[0]
        area = win.screen.areas[0]
        area.type = "IMAGE_EDITOR"
        area.spaces.active.image = plot.image
        ensure_interaction(win)
        return {"FINISHED"}


class IFG_OT_show_plot_here(bpy.types.Operator):
    """Show a new S-parameter plot in this Image Editor"""

    bl_idname = "ifg.show_plot_here"
    bl_label = "Show Plot Here"
    sparam: EnumProperty(name="S-parameter", items=props.sparam_items)

    @classmethod
    def poll(cls, context):
        return context.area is not None and context.area.type == "IMAGE_EDITOR"

    def execute(self, context):
        plot = _new_plot(context.scene.ifg, self.sparam)
        context.area.spaces.active.image = plot.image
        ensure_interaction(context.window)
        return {"FINISHED"}


class IFG_OT_close_plot(bpy.types.Operator):
    """Remove this plot (its window or area stays open as an empty Image Editor)"""

    bl_idname = "ifg.close_plot"
    bl_label = "Close Plot"
    uid: IntProperty()

    def execute(self, context):
        settings = context.scene.ifg
        for k, plot in enumerate(settings.plots):
            if plot.uid == self.uid:
                img = plot.image
                settings.plots.remove(k)
                if img is not None:
                    bpy.data.images.remove(img)
                break
        state.redraw_plots()
        return {"FINISHED"}


class IFG_OT_plot_interact(bpy.types.Operator):
    """Mouse interaction for the plots in one window: hover readout, click = marker"""

    bl_idname = "ifg.plot_interact"
    bl_label = "Plot Mouse Interaction"
    bl_options = {"INTERNAL"}

    def invoke(self, context, event):
        key = context.window.as_pointer()
        if key in state.rt.interact_windows:
            return {"CANCELLED"}
        state.rt.interact_windows.add(key)
        self._window_key = key
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def _stop(self):
        state.rt.interact_windows.discard(self._window_key)
        return {"CANCELLED"}

    def modal(self, context, event):
        if self._window_key not in state.rt.interact_windows:  # add-on disabled or file loaded
            return {"CANCELLED"}
        window = context.window
        if window is None or not hasattr(context.scene, "ifg"):
            return self._stop()

        hit = None
        for area, region, _plot in _plot_areas(window):
            x = event.mouse_x - region.x
            y = event.mouse_y - region.y
            if 0 <= x < region.width and 0 <= y < region.height:
                hit = (area, x, y)
                break

        # hover: remember the position for the area under the mouse, forget the others
        for key in list(state.rt.hover):
            if hit is None or key != hit[0].as_pointer():
                del state.rt.hover[key]
                state.redraw_plots()
        if hit is None:
            return {"PASS_THROUGH"}
        area, x, y = hit
        akey = area.as_pointer()
        if event.type == "MOUSEMOVE":
            state.rt.hover[akey] = (x, y)
            area.tag_redraw()
            return {"PASS_THROUGH"}

        panels = state.rt.panels.get(akey, [])
        panel = next((p for p in panels if p.contains(x, y)), None)
        if panel is None or event.value != "PRESS":
            return {"PASS_THROUGH"}
        settings = context.scene.ifg
        if event.type == "LEFTMOUSE" and not (event.ctrl or event.alt or event.shift):
            add_marker(settings, panel.freq_at(x))
            state.redraw_plots()
            return {"RUNNING_MODAL"}
        if event.type == "RIGHTMOUSE":
            best, best_d = None, MARKER_PICK_PX * context.preferences.system.ui_scale
            for k, m in enumerate(settings.markers):
                d = abs(panel.x_of(m.freq_ghz) - x)
                if d <= best_d:
                    best, best_d = k, d
            if best is not None:
                settings.markers.remove(best)
                state.redraw_plots()
                return {"RUNNING_MODAL"}
        return {"PASS_THROUGH"}


def _start_all_interactions():
    wm = bpy.context.window_manager
    if wm is not None and hasattr(bpy.types.Scene, "ifg"):
        for win in wm.windows:
            ensure_interaction(win)
    return None  # run once


@persistent
def _on_load_pre(*_args):
    state.rt.interact_windows.clear()
    state.rt.hover.clear()
    state.rt.panels.clear()


@persistent
def _on_load_post(*_args):
    bpy.app.timers.register(_start_all_interactions, first_interval=0.2)


classes = (
    IFG_OT_new_plot_pane,
    IFG_OT_new_plot_window,
    IFG_OT_show_plot_here,
    IFG_OT_close_plot,
    IFG_OT_plot_interact,
)


def register() -> None:
    bpy.app.handlers.load_pre.append(_on_load_pre)
    bpy.app.handlers.load_post.append(_on_load_post)
    if not bpy.app.background:
        bpy.app.timers.register(_start_all_interactions, first_interval=0.5)


def unregister() -> None:
    state.rt.interact_windows.clear()  # running modals see this and end
    for lst, fn in (
        (bpy.app.handlers.load_pre, _on_load_pre),
        (bpy.app.handlers.load_post, _on_load_post),
    ):
        if fn in lst:
            lst.remove(fn)
