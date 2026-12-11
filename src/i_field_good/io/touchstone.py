"""Touchstone version 1 reader (``.sNp``), as written by CST.

Only S-parameters are supported. Things worth knowing:

- For 2-port files, each line is ordered S11 S21 S12 S22 (a Touchstone 1 quirk);
  for 3 and more ports, the matrix is written row by row (S11 S12 S13 ...) and
  rows may wrap over several lines.
- CST writes ``R 50`` even when the data is *not* renormalised, and says so in a
  comment. In that case :attr:`Touchstone.z0_ohm` is ``None``: the data is
  normalised to each port's own impedance, not to 50 ohm.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from i_field_good.units import freq_to_hz

_PORTS_FROM_SUFFIX = re.compile(r"\.s(\d+)p$", re.IGNORECASE)
_PARAMS_COMMENT = re.compile(r"Parameters\s*=\s*\{(.*)\}")
_PORT_COMMENT = re.compile(r"Touchstone port\s*(\d+)\s*=\s*(.+?)\s*$")
_NOT_RENORMALISED = "not renormalized"


@dataclass
class Touchstone:
    """S-parameters of one Touchstone file, in SI units."""

    freq_hz: np.ndarray
    """Frequencies in Hz, shape ``(n_freq,)``."""
    s: np.ndarray
    """Complex S-matrix, shape ``(n_freq, P, P)``; ``s[k, i, j]`` is S_(i+1)(j+1)."""
    z0_ohm: float | None
    """Reference impedance, or ``None`` if normalised to the port impedances."""
    data_format: str
    """Format used in the file: ``"RI"``, ``"MA"`` or ``"DB"`` (for information only)."""
    parameters: dict[str, float] = field(default_factory=dict)
    """Model parameters from CST's ``! Parameters = {...}`` comment, if present."""
    port_labels: dict[int, str] = field(default_factory=dict)
    """Port descriptions from CST's ``! Touchstone port N = ...`` comments."""

    @property
    def n_ports(self) -> int:
        return self.s.shape[1]


def read_touchstone(path: str | Path) -> Touchstone:
    """Read a Touchstone 1 ``.sNp`` file with S-parameters."""
    path = Path(path)
    m = _PORTS_FROM_SUFFIX.search(path.name)
    if not m:
        raise ValueError(f"{path.name}: cannot tell the number of ports (expected .sNp)")
    n_ports = int(m.group(1))

    unit, kind, fmt, z0 = "GHz", "S", "MA", 50.0  # Touchstone defaults
    parameters: dict[str, float] = {}
    port_labels: dict[int, str] = {}
    renormalised = True
    seen_option = False
    numbers: list[float] = []

    with path.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            data, _, comment = line.partition("!")
            if comment:
                _parse_comment(comment, parameters, port_labels)
                if _NOT_RENORMALISED in comment.lower():
                    renormalised = False
            data = data.strip()
            if not data:
                continue
            if data.startswith("["):
                raise ValueError(f"{path.name}: Touchstone 2 keywords are not supported")
            if data.startswith("#"):
                if not seen_option:  # only the first option line counts
                    unit, kind, fmt, z0 = _parse_option_line(data, unit, kind, fmt, z0)
                    seen_option = True
                continue
            numbers.extend(float(t) for t in data.split())

    if kind != "S":
        raise ValueError(f"{path.name}: only S-parameters are supported, file has {kind}")

    per_freq = 1 + 2 * n_ports * n_ports
    if len(numbers) % per_freq:
        raise ValueError(
            f"{path.name}: {len(numbers)} numbers do not split into blocks of {per_freq} "
            f"({n_ports} ports)"
        )
    table = np.asarray(numbers, dtype=np.float64).reshape(-1, per_freq)
    freq_hz = table[:, 0] * freq_to_hz(unit)
    pairs = table[:, 1:].reshape(len(table), n_ports * n_ports, 2)
    values = _to_complex(pairs[..., 0], pairs[..., 1], fmt)
    s = values.reshape(len(table), n_ports, n_ports)
    if n_ports == 2:
        s = s.transpose(0, 2, 1)  # file order S11 S21 S12 S22 is column-major

    if np.any(np.diff(freq_hz) <= 0):
        raise ValueError(f"{path.name}: frequencies are not strictly increasing")

    return Touchstone(
        freq_hz=freq_hz,
        s=s,
        z0_ohm=z0 if renormalised else None,
        data_format=fmt,
        parameters=parameters,
        port_labels=port_labels,
    )


def _parse_option_line(
    line: str, unit: str, kind: str, fmt: str, z0: float
) -> tuple[str, str, str, float]:
    tokens = line[1:].split()
    i = 0
    while i < len(tokens):
        t = tokens[i].upper()
        if t in {"HZ", "KHZ", "MHZ", "GHZ", "THZ"}:
            unit = t
        elif t in {"S", "Y", "Z", "H", "G"}:
            kind = t
        elif t in {"RI", "MA", "DB"}:
            fmt = t
        elif t == "R" and i + 1 < len(tokens):
            z0 = float(tokens[i + 1])
            i += 1
        else:
            raise ValueError(f"unknown token {tokens[i]!r} in option line {line!r}")
        i += 1
    return unit, kind, fmt, z0


def _to_complex(a: np.ndarray, b: np.ndarray, fmt: str) -> np.ndarray:
    if fmt == "RI":
        return a + 1j * b
    angle = np.deg2rad(b)
    mag = a if fmt == "MA" else 10.0 ** (a / 20.0)
    return mag * np.exp(1j * angle)


def _parse_comment(comment: str, parameters: dict[str, float], ports: dict[int, str]) -> None:
    if m := _PARAMS_COMMENT.search(comment):
        for item in m.group(1).split(";"):
            name, sep, value = item.partition("=")
            if sep:
                try:
                    parameters[name.strip()] = float(value)
                except ValueError:
                    pass  # expressions or text values are skipped
    elif m := _PORT_COMMENT.search(comment):
        ports[int(m.group(1))] = m.group(2)
