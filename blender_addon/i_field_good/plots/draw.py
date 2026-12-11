"""Draws an S-parameter plot into an Image Editor area (gpu + blf).

An Image Editor shows a plot when its image is the one stored in an ``IFG_Plot``.
All numbers come from ``core.plot``; this module only turns them into pixels.
"""

from __future__ import annotations

import math
import traceback
from dataclasses import dataclass

import blf
import bpy
import gpu
from gpu_extras.batch import batch_for_shader

from .. import props, state
from ..core import plot as P
from ..core.sparams import nearest_freq_index
from . import style

FONT = 0
_reported_errors: set[str] = set()


@dataclass
class Curve:
    label: str
    color: tuple[float, float, float, float]
    index: tuple[int, ...]
    available: bool


# --------------------------------------------------------------------- primitives


def _rect(x0, y0, x1, y1, color) -> None:
    sh = gpu.shader.from_builtin("UNIFORM_COLOR")
    batch = batch_for_shader(
        sh,
        "TRIS",
        {"pos": ((x0, y0), (x1, y0), (x1, y1), (x0, y1))},
        indices=((0, 1, 2), (0, 2, 3)),
    )
    sh.uniform_float("color", color)
    batch.draw(sh)


def _lines(points, color, width=1.0, strip=True) -> None:
    if len(points) < 2:
        return
    sh = gpu.shader.from_builtin("POLYLINE_UNIFORM_COLOR")
    batch = batch_for_shader(sh, "LINE_STRIP" if strip else "LINES", {"pos": points})
    sh.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
    sh.uniform_float("lineWidth", width)
    sh.uniform_float("color", color)
    batch.draw(sh)


def _outline(x0, y0, x1, y1, color, width=1.0) -> None:
    _lines([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)], color, width)


def _text_size(text: str, size: float) -> tuple[float, float]:
    blf.size(FONT, size)
    return blf.dimensions(FONT, text)


def _text(x, y, text, size, color=style.TEXT, halign="left", valign="bottom", rotate=False):
    blf.size(FONT, size)
    w, _ = blf.dimensions(FONT, text)
    cap = size * 0.72  # approximate cap height; dimensions() varies with descenders
    if rotate:
        dx = {"left": 0.0, "center": -w / 2, "right": -w}[halign]
        dy = {"bottom": 0.0, "center": -cap / 2, "top": -cap}[valign]
        blf.enable(FONT, blf.ROTATION)
        blf.rotation(FONT, math.pi / 2)
        blf.position(FONT, x - dy, y + dx, 0)
    else:
        dx = {"left": 0.0, "center": -w / 2, "right": -w}[halign]
        dy = {"bottom": 0.0, "center": -cap / 2, "top": -cap}[valign]
        blf.position(FONT, x + dx, y + dy, 0)
    blf.color(FONT, *color)
    blf.draw(FONT, text)
    if rotate:
        blf.disable(FONT, blf.ROTATION)


def _readout_box(x, y_top, title, rows, s, bounds) -> None:
    """Small legend-like box: a title line and one ``(color, text)`` row per curve."""
    fs = style.FONT_SIZE * s
    pad, swatch, line_h = 5 * s, 16 * s, fs * 1.4
    width = max([_text_size(title, fs)[0]] + [_text_size(t, fs)[0] + swatch + pad for _, t in rows])
    width += 2 * pad
    height = line_h * (len(rows) + 1) + pad
    x = x + 8 * s if x + 8 * s + width <= bounds[2] else x - 8 * s - width
    x = max(bounds[0], x)
    y_top = min(y_top, bounds[3])
    y0 = max(bounds[1], y_top - height)
    _rect(x, y0, x + width, y0 + height, style.LEGEND_FACE)
    _outline(x, y0, x + width, y0 + height, style.LEGEND_EDGE)
    y = y0 + height - pad - line_h / 2
    _text(x + pad, y, title, fs, style.TEXT, valign="center")
    for color, text in rows:
        y -= line_h
        _lines([(x + pad, y), (x + pad + swatch - 4 * s, y)], color, 2.5 * s)
        _text(x + pad + swatch, y, text, fs, style.TEXT, valign="center")


# --------------------------------------------------------------------- data


def _curves(settings, data) -> list[Curve]:
    params = data.dataset.manifest.parameters
    names = [p.name for p in params]

    def label(index):
        return P.run_label(names, [float(p.values[k]) for p, k in zip(params, index, strict=True)])

    live = props.current_index(settings)
    live_key = ",".join(map(str, live))
    curves = []
    if not any(pin.key == live_key for pin in settings.pinned):
        curves.append(Curve(label(live) + "  (selected)", style.CYCLE[0], live, True))
    for pin in settings.pinned:
        if pin.show:
            idx = tuple(int(k) for k in pin.key.split(","))
            tag = "  (selected)" if pin.key == live_key else ""
            curves.append(Curve(pin.label + tag, style.color_slot(pin.color), idx, True))
    for c in curves:
        c.available = bool(data.cube.available[c.index])
        if not c.available:
            c.label += "  (no data)"
    return curves


def _fmt_value(v: float, quantity: str) -> str:
    if not math.isfinite(v):
        return "-"
    return f"{v:.2f} dB" if quantity == "DB" else f"{v:.1f}°"


# --------------------------------------------------------------------- main


def draw_callback() -> None:
    context = bpy.context
    space = context.space_data
    if space is None or space.type != "IMAGE_EDITOR" or not hasattr(context.scene, "ifg"):
        return
    settings = context.scene.ifg
    plot = props.plot_for_image(settings, space.image)
    if plot is None:
        return
    gpu.state.blend_set("ALPHA")
    try:
        _draw(context, settings, plot)
    except Exception:
        msg = traceback.format_exc()
        if msg not in _reported_errors:  # print once, not on every redraw
            _reported_errors.add(msg)
            print("i-field-good: plot drawing failed\n" + msg)
        s = context.preferences.system.ui_scale
        _text(
            10 * s,
            10 * s,
            "Plot error, see the system console",
            style.FONT_SIZE * s,
            (0.8, 0, 0, 1),
        )
    finally:
        gpu.state.blend_set("NONE")


def _message(w, h, s, text) -> None:
    _text(w / 2, h / 2, text, style.FONT_SIZE * s, style.TEXT_DIM, halign="center", valign="center")


def _draw(context, settings, plot) -> None:
    region = context.region
    w, h = region.width, region.height
    s = context.preferences.system.ui_scale
    fs = style.FONT_SIZE * s
    area_key = context.area.as_pointer()
    state.rt.panels[area_key] = []
    _rect(0, 0, w, h, style.BACKGROUND)

    i, j = plot.ports
    title = f"S{i}{j}"
    data = state.loaded(settings)
    if data is None:
        err = state.load_error(settings)
        _text(w / 2, h - 18 * s, title, style.TITLE_SIZE * s, halign="center", valign="center")
        _message(w, h, s, err or "Open a dataset: 3D Viewport sidebar (N) > i-field-good")
        return
    cube = data.cube
    if max(i, j) > cube.n_ports:
        _message(w, h, s, f"{title} does not exist: the dataset has {cube.n_ports} ports")
        return

    freq = cube.freq_hz / 1e9
    f_lo = plot.f_min_ghz if plot.f_min_ghz > 0 else float(freq[0])
    f_hi = plot.f_max_ghz if plot.f_max_ghz > 0 else float(freq[-1])
    if f_hi <= f_lo:
        f_lo, f_hi = float(freq[0]), float(freq[-1])
    win = P.freq_window(freq, f_lo, f_hi)
    fx = freq[win]

    quantities = {"BOTH": ["DB", "PHASE"], "DB": ["DB"], "PHASE": ["PHASE"]}[plot.view]
    left, right, top, bottom, gap = 70 * s, 18 * s, 34 * s, 46 * s, 16 * s
    n = len(quantities)
    panel_h = (h - top - bottom - gap * (n - 1)) / n
    x0, x1 = left, w - right
    if x1 - x0 < 120 * s or panel_h < 50 * s:
        _message(w, h, s, "Area too small for the plot")
        return

    dataset_name = data.dataset.root.name
    _text(w / 2, h - top / 2, title, style.TITLE_SIZE * s, halign="center", valign="center")
    _text(8 * s, h - top / 2, dataset_name, fs * 0.9, style.TEXT_DIM, valign="center")

    curves = _curves(settings, data)
    x_step = P.nice_step(f_hi - f_lo, max(3, int((x1 - x0) / (80 * s))))
    x_ticks = [
        t for t in P.ticks(math.ceil(f_lo / x_step) * x_step, f_hi, x_step) if t <= f_hi + 1e-9
    ]
    xm = P.Mapping(f_lo, f_hi, x0, x1)
    marker_freqs = [m.freq_ghz for m in settings.markers]
    hover = state.rt.hover.get(area_key)

    for k, q in enumerate(quantities):
        y1 = h - top - k * (panel_h + gap)
        y0 = y1 - panel_h
        ys = [P.trace(cube.s, c.index, i, j, q, plot.unwrap)[win] for c in curves]
        lo, hi, step = P.y_limits(ys, q, plot.unwrap)
        ym = P.Mapping(lo, hi, y0, y1)
        y_ticks = P.ticks(lo, hi, step)

        _rect(x0, y0, x1, y1, style.AXES_FACE)
        # grid
        grid = []
        for t in x_ticks:
            px = float(xm.to_px(t))
            grid += [(px, y0), (px, y1)]
        for t in y_ticks:
            py = float(ym.to_px(t))
            grid += [(x0, py), (x1, py)]
        _lines(grid, style.GRID, 1.0, strip=False)

        # curves
        for c, y in zip(curves, ys, strict=True):
            pieces = (
                P.split_at_jumps(fx, y, 180.0) if (q == "PHASE" and not plot.unwrap) else [(fx, y)]
            )
            for px_, py_ in pieces:
                for seg in P.visible_polyline(xm.to_px(px_), ym.to_px(py_)):
                    _lines(seg.tolist(), c.color, style.LINE_WIDTH * s)

        # markers
        for mk, f_m in enumerate(marker_freqs):
            if f_lo <= f_m <= f_hi:
                px = float(xm.to_px(f_m))
                _lines([(px, y0), (px, y1)], style.MARKER, 1.0 * s)
                if k == 0:
                    _text(px, y1 + 3 * s, f"M{mk + 1}", fs * 0.9, style.MARKER, halign="center")

        # spines, ticks, labels
        _outline(x0, y0, x1, y1, style.SPINE, 1.0 * s)
        tick_len = 3.5 * s
        tick_segs = []
        for t in y_ticks:
            py = float(ym.to_px(t))
            tick_segs += [(x0 - tick_len, py), (x0, py)]
            _text(
                x0 - tick_len - 3 * s,
                py,
                P.format_tick(t, step),
                fs,
                halign="right",
                valign="center",
            )
        for t in x_ticks:
            px = float(xm.to_px(t))
            tick_segs += [(px, y0 - tick_len), (px, y0)]
            if k == n - 1:
                _text(
                    px,
                    y0 - tick_len - 3 * s,
                    P.format_tick(t, x_step),
                    fs,
                    halign="center",
                    valign="top",
                )
        _lines(tick_segs, style.SPINE, 1.0 * s, strip=False)
        ylabel = f"|{title}| (dB)" if q == "DB" else f"Phase {title} (°)"
        _text(14 * s, (y0 + y1) / 2, ylabel, fs, halign="center", valign="center", rotate=True)
        if k == n - 1:
            _text((x0 + x1) / 2, 8 * s, "Frequency (GHz)", fs, halign="center", valign="bottom")

        hit = state.PanelHit(x0, y0, x1, y1, f_lo, f_hi)
        state.rt.panels[area_key].append(hit)

        # marker readouts, stacked at the top of the panel
        bounds = (x0, y0, x1, y1)
        y_box = y1 - 4 * s
        for mk, f_m in enumerate(marker_freqs):
            if not (f_lo <= f_m <= f_hi) or not curves:
                continue
            kk = nearest_freq_index(fx, f_m)
            rows = [(c.color, _fmt_value(float(y[kk]), q)) for c, y in zip(curves, ys, strict=True)]
            _readout_box(
                float(xm.to_px(f_m)), y_box, f"M{mk + 1}  {fx[kk]:.3f} GHz", rows, s, bounds
            )

        # hover crosshair and readout
        if hover is not None and x0 <= hover[0] <= x1 and len(fx):
            f_h = xm.to_data(hover[0])
            kk = nearest_freq_index(fx, f_h)
            px = float(xm.to_px(fx[kk]))
            _lines([(px, y0), (px, y1)], style.HOVER, 1.0 * s)
            for c, y in zip(curves, ys, strict=True):
                v = float(y[kk])
                if math.isfinite(v):
                    py = float(ym.to_px(v))
                    _rect(px - 3 * s, py - 3 * s, px + 3 * s, py + 3 * s, c.color)
            if hit.contains(*hover):
                rows = [
                    (c.color, _fmt_value(float(y[kk]), q)) for c, y in zip(curves, ys, strict=True)
                ]
                _readout_box(hover[0], hover[1] - 10 * s, f"{fx[kk]:.3f} GHz", rows, s, bounds)

    _legend(curves, x1, h - top, s, fs)


def _legend(curves, x_right, y_top, s, fs) -> None:
    if not curves:
        return
    pad, swatch, line_h = 6 * s, 22 * s, fs * 1.45
    width = max(_text_size(c.label, fs)[0] for c in curves) + swatch + 3 * pad
    height = line_h * len(curves) + pad
    x = x_right - width - 6 * s
    y1 = y_top - 6 * s
    y0 = y1 - height
    _rect(x, y0, x + width, y1, style.LEGEND_FACE)
    _outline(x, y0, x + width, y1, style.LEGEND_EDGE)
    y = y1 - pad / 2 - line_h / 2
    for c in curves:
        _lines([(x + pad, y), (x + pad + swatch - 4 * s, y)], c.color, style.LINE_WIDTH * s * 1.3)
        color = style.TEXT if c.available else style.TEXT_DIM
        _text(x + pad + swatch, y, c.label, fs, color, valign="center")
        y -= line_h


_handle = None


def register() -> None:
    global _handle
    _handle = bpy.types.SpaceImageEditor.draw_handler_add(draw_callback, (), "WINDOW", "POST_PIXEL")


def unregister() -> None:
    global _handle
    if _handle is not None:
        bpy.types.SpaceImageEditor.draw_handler_remove(_handle, "WINDOW")
        _handle = None
