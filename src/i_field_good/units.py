"""Unit names as CST writes them, and their factors to SI."""

from __future__ import annotations

LENGTH_TO_M: dict[str, float] = {
    "m": 1.0,
    "cm": 1e-2,
    "mm": 1e-3,
    "um": 1e-6,
    "µm": 1e-6,
    "nm": 1e-9,
    "ft": 0.3048,
    "in": 0.0254,
    "mil": 25.4e-6,
}

FREQ_TO_HZ: dict[str, float] = {
    "hz": 1.0,
    "khz": 1e3,
    "mhz": 1e6,
    "ghz": 1e9,
    "thz": 1e12,
}


def length_to_m(unit: str) -> float:
    """Factor that converts a length in ``unit`` to metres."""
    try:
        return LENGTH_TO_M[unit.strip()]
    except KeyError:
        raise ValueError(f"unknown length unit {unit!r}") from None


def freq_to_hz(unit: str) -> float:
    """Factor that converts a frequency in ``unit`` to hertz (case-insensitive)."""
    try:
        return FREQ_TO_HZ[unit.strip().lower()]
    except KeyError:
        raise ValueError(f"unknown frequency unit {unit!r}") from None
