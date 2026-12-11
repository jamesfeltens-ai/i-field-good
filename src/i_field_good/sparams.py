"""Derived S-parameter quantities: dB, phase, group delay, selection.

Arrays follow the cube layout ``(..., n_freq, P, P)``, so the frequency axis is
``-3`` by default. A single ``S_ij`` trace ``(..., n_freq)`` works too with
``freq_axis=-1``.
"""

from __future__ import annotations

import numpy as np


def s_ij(s: np.ndarray, i: int, j: int) -> np.ndarray:
    """Select S_ij with 1-based port numbers: ``s_ij(cube, 2, 1)`` is S21."""
    n = s.shape[-1]
    if not (1 <= i <= n and 1 <= j <= n):
        raise ValueError(f"S{i}{j} does not exist for {n} ports")
    return s[..., i - 1, j - 1]


def to_db(s: np.ndarray) -> np.ndarray:
    """Magnitude in dB, ``20·log10|s|``. Zero gives -inf, NaN stays NaN."""
    with np.errstate(divide="ignore"):
        return 20.0 * np.log10(np.abs(s))


def phase_deg(s: np.ndarray, unwrap: bool = False, freq_axis: int = -3) -> np.ndarray:
    """Phase in degrees, wrapped to (-180, 180] or unwrapped along frequency."""
    ph = np.angle(s)
    if unwrap:
        ph = np.unwrap(ph, axis=freq_axis)
    return np.rad2deg(ph)


def group_delay(freq_hz: np.ndarray, s: np.ndarray, freq_axis: int = -3) -> np.ndarray:
    """Group delay ``-dφ/dω`` in seconds, from the unwrapped phase.

    Uses central differences (one-sided at the ends), so it works on uneven
    frequency steps.
    """
    ph = np.unwrap(np.angle(s), axis=freq_axis)
    omega = 2.0 * np.pi * np.asarray(freq_hz, dtype=np.float64)
    return -np.gradient(ph, omega, axis=freq_axis)


def nearest_freq_index(freq_hz: np.ndarray, f_hz: float) -> int:
    """Index of the frequency point closest to ``f_hz``."""
    return int(np.argmin(np.abs(np.asarray(freq_hz) - f_hz)))
