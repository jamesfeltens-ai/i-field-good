"""Runtime state that must not be saved in the .blend: loaded data, hover, layouts."""

from __future__ import annotations

from dataclasses import dataclass, field

import bpy

from .core.sweep import SParamCube, SweepDataset


@dataclass
class Loaded:
    dataset: SweepDataset
    cube: SParamCube


@dataclass
class PanelHit:
    """Where one plot panel was drawn, so mouse clicks can be mapped back to data."""

    x0: float
    y0: float
    x1: float
    y1: float
    f_lo_ghz: float
    f_hi_ghz: float

    def contains(self, x: float, y: float) -> bool:
        return self.x0 <= x <= self.x1 and self.y0 <= y <= self.y1

    def freq_at(self, x: float) -> float:
        t = (x - self.x0) / (self.x1 - self.x0)
        return self.f_lo_ghz + t * (self.f_hi_ghz - self.f_lo_ghz)

    def x_of(self, f_ghz: float) -> float:
        t = (f_ghz - self.f_lo_ghz) / (self.f_hi_ghz - self.f_lo_ghz)
        return self.x0 + t * (self.x1 - self.x0)


@dataclass
class Runtime:
    datasets: dict[str, Loaded] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)
    hover: dict[int, tuple[float, float]] = field(default_factory=dict)
    """area pointer -> mouse position in region pixels."""
    panels: dict[int, list[PanelHit]] = field(default_factory=dict)
    """area pointer -> panels drawn there last time."""
    interact_windows: set[int] = field(default_factory=set)
    """windows that run the mouse-interaction modal operator."""
    slider_sig: tuple | None = None
    """parameters the sweep sliders were last defined for (props.define_sliders)."""
    n_sliders: int = 0
    enum_keep: dict = field(default_factory=dict)
    """Blender needs dynamic enum strings kept alive on the Python side."""


rt = Runtime()


def abspath(settings) -> str:
    return bpy.path.abspath(settings.dataset_path) if settings.dataset_path else ""


def loaded(settings) -> Loaded | None:
    """The dataset of these settings, loaded on first use and then cached."""
    path = abspath(settings)
    if not path:
        return None
    if path in rt.datasets:
        return rt.datasets[path]
    if path in rt.errors:
        return None
    try:
        ds = SweepDataset.open(path)
        item = Loaded(ds, ds.sparams())
    except Exception as exc:  # shown in the UI instead of a traceback
        rt.errors[path] = f"{type(exc).__name__}: {exc}"
        return None
    rt.datasets[path] = item
    return item


def load_error(settings) -> str:
    return rt.errors.get(abspath(settings), "")


def forget(settings) -> None:
    path = abspath(settings)
    rt.datasets.pop(path, None)
    rt.errors.pop(path, None)


def redraw_plots() -> None:
    wm = bpy.context.window_manager
    if wm is None:
        return
    for win in wm.windows:
        for area in win.screen.areas:
            if area.type in {"IMAGE_EDITOR", "VIEW_3D"}:
                area.tag_redraw()
