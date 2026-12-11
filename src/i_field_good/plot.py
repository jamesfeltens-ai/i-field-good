"""Plot layout math: traces, axis limits, ticks, data <-> pixel mapping.

Pure numpy, so the Blender plot editor only has to draw what this computes.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .sparams import phase_deg, s_ij, to_db

QUANTITIES = ("DB", "PHASE")
_NICE_STEPS = (1.0, 2.0, 2.5, 5.0, 10.0)


def trace(
    s_cube: np.ndarray,
    index: tuple[int, ...],
    i: int,
    j: int,
    quantity: str,
    unwrap: bool = False,
) -> np.ndarray:
    """One curve over frequency: ``|S_ij|`` in dB or its phase in degrees for one run."""
    s = s_ij(s_cube[tuple(index)], i, j)  # (n_freq,)
    if quantity == "DB":
        return to_db(s)
    if quantity == "PHASE":
        return phase_deg(s, unwrap=unwrap, freq_axis=-1)
    raise ValueError(f"unknown quantity {quantity!r}")


def nice_step(span: float, target_ticks: int = 6) -> float:
    """A 1 / 2 / 2.5 / 5 x 10^k step that gives about ``target_ticks`` ticks over ``span``."""
    if not math.isfinite(span) or span <= 0:
        return 1.0
    raw = span / max(target_ticks - 1, 1)
    mag = 10.0 ** math.floor(math.log10(raw))
    for m in _NICE_STEPS:
        if m * mag >= raw * (1 - 1e-9):
            return m * mag
    return 10.0 * mag


def nice_limits(
    lo: float, hi: float, target_ticks: int = 6, min_span: float = 0.0
) -> tuple[float, float, float]:
    """Expand ``[lo, hi]`` to whole tick steps. Returns ``(lo, hi, step)``.

    ``min_span`` keeps nearly flat data (e.g. |S21| = 0.000 dB) from being
    blown up into noise.
    """
    if not (math.isfinite(lo) and math.isfinite(hi)):
        lo, hi = 0.0, 1.0
    if hi < lo:
        lo, hi = hi, lo
    span = hi - lo
    if span < min_span or span == 0:
        mid = 0.5 * (lo + hi)
        half = 0.5 * max(min_span, abs(mid) * 0.1, 1e-12)
        lo, hi = mid - half, mid + half
    step = nice_step(hi - lo, target_ticks)
    return math.floor(lo / step + 1e-9) * step, math.ceil(hi / step - 1e-9) * step, step


def ticks(lo: float, hi: float, step: float) -> np.ndarray:
    """Tick positions from ``lo`` to ``hi`` (inclusive) at ``step``."""
    n = round((hi - lo) / step)
    return lo + step * np.arange(n + 1)


def y_limits(
    curves: list[np.ndarray], quantity: str, unwrap: bool = False
) -> tuple[float, float, float]:
    """Axis limits for the curves of one panel: ``(lo, hi, step)``."""
    if quantity == "PHASE" and not unwrap:
        return -180.0, 180.0, 90.0
    finite = [c[np.isfinite(c)] for c in curves]
    finite = [c for c in finite if c.size]
    if not finite:
        return (-1.0, 0.0, 0.2) if quantity == "DB" else (-180.0, 180.0, 90.0)
    lo = min(float(c.min()) for c in finite)
    hi = max(float(c.max()) for c in finite)
    return nice_limits(lo, hi, min_span=1.0 if quantity == "DB" else 10.0)


def format_tick(value: float, step: float) -> str:
    """Tick label with just enough decimals for ``step`` (and no "-0")."""
    decimals = max(0, -math.floor(math.log10(step) + 1e-9)) if step > 0 else 0
    if step > 0 and abs(step * 10**decimals - round(step * 10**decimals)) > 1e-6:
        decimals += 1  # e.g. 2.5
    text = f"{value:.{decimals}f}"
    return "0" if float(text) == 0 else text


@dataclass(frozen=True)
class Mapping:
    """Linear map between a data interval and a pixel interval."""

    d0: float
    d1: float
    p0: float
    p1: float

    def to_px(self, v: np.ndarray | float) -> np.ndarray | float:
        return self.p0 + (np.asarray(v) - self.d0) * (self.p1 - self.p0) / (self.d1 - self.d0)

    def to_data(self, p: float) -> float:
        return self.d0 + (p - self.p0) * (self.d1 - self.d0) / (self.p1 - self.p0)


def value_at(x: np.ndarray, y: np.ndarray, xq: float) -> float:
    """Linear interpolation of a curve at ``xq``; NaN outside the data."""
    if not (x[0] <= xq <= x[-1]):
        return math.nan
    return float(np.interp(xq, x, y))


def run_label(names: list[str], values: list[float]) -> str:
    """Legend text for a run, e.g. ``"a=3.76, b=1.88"``."""
    return ", ".join(f"{n}={v:g}" for n, v in zip(names, values, strict=True))


def visible_polyline(x_px: np.ndarray, y_px: np.ndarray) -> list[np.ndarray]:
    """Split a curve at NaNs into pieces of ``(k, 2)`` points (k >= 2), for line strips."""
    pts = np.column_stack([x_px, y_px])
    ok = np.isfinite(pts).all(axis=1)
    pieces, start = [], None
    for k, good in enumerate([*ok, False]):
        if good and start is None:
            start = k
        elif not good and start is not None:
            if k - start >= 2:
                pieces.append(pts[start:k])
            start = None
    return pieces


def split_at_jumps(
    x: np.ndarray, y: np.ndarray, jump: float
) -> list[tuple[np.ndarray, np.ndarray]]:
    """Split a curve where consecutive values jump by more than ``jump``.

    Used for wrapped phase, so the -180/+180 wrap is not drawn as a vertical line.
    """
    with np.errstate(invalid="ignore"):
        cuts = np.flatnonzero(np.abs(np.diff(y)) > jump) + 1
    return list(zip(np.split(x, cuts), np.split(y, cuts), strict=True))


def freq_window(freq: np.ndarray, lo: float, hi: float) -> slice:
    """Index slice of the samples inside ``[lo, hi]`` (freq sorted ascending)."""
    start = int(np.searchsorted(freq, lo, side="left"))
    stop = int(np.searchsorted(freq, hi, side="right"))
    return slice(start, stop)


def nearest_index(values: np.ndarray, v: float) -> int:
    """Index of the value closest to ``v`` (values in any order; first one wins a tie)."""
    return int(np.argmin(np.abs(np.asarray(values, dtype=np.float64) - v)))


def display_decimals(values: np.ndarray, max_decimals: int = 6) -> int:
    """Fewest decimals (>= 2) that show every value exactly, e.g. 3.755 -> 3."""
    for d in range(2, max_decimals + 1):
        if np.allclose(np.round(values, d), values, rtol=0, atol=1e-12):
            return d
    return max_decimals
