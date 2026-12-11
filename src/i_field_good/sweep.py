"""A sweep dataset: parameter axes, run table and the S-parameter cube."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from i_field_good.io.manifest import Manifest, RunEntry, RunInfo, load_manifest, load_run
from i_field_good.io.touchstone import Touchstone, read_touchstone


@dataclass
class SParamCube:
    """S-parameters of all runs on one common frequency axis."""

    freq_hz: np.ndarray
    """Shape ``(n_freq,)``."""
    s: np.ndarray
    """Complex, shape ``(*sweep_shape, n_freq, P, P)``; NaN where a run is missing or failed."""
    available: np.ndarray
    """Bool, shape ``sweep_shape``: True where the run's data is in the cube."""
    z0_ohm: float | None
    """Reference impedance, or ``None`` if normalised to the port impedances."""

    @property
    def n_ports(self) -> int:
        return self.s.shape[-1]


class SweepDataset:
    """Read access to a dataset folder written by the CST macro."""

    def __init__(self, manifest: Manifest) -> None:
        self.manifest = manifest
        self._by_index = {r.index: r for r in manifest.runs}
        self._by_id = {r.id: r for r in manifest.runs}

    @classmethod
    def open(cls, path: str | Path) -> SweepDataset:
        """Open a dataset folder (or its ``manifest.json``)."""
        return cls(load_manifest(path))

    @property
    def root(self) -> Path:
        return self.manifest.root

    @property
    def shape(self) -> tuple[int, ...]:
        return self.manifest.shape

    @property
    def parameter_names(self) -> list[str]:
        return [p.name for p in self.manifest.parameters]

    def axis_values(self, name_or_axis: str | int) -> np.ndarray:
        """Values of one sweep axis, by parameter name or axis number."""
        if isinstance(name_or_axis, str):
            name_or_axis = self.parameter_names.index(name_or_axis)
        return self.manifest.parameters[name_or_axis].values

    @property
    def runs(self) -> list[RunEntry]:
        return self.manifest.runs

    def run_at(self, index: tuple[int, ...]) -> RunEntry | None:
        """The run at a sweep index, or ``None`` if the manifest has none there."""
        return self._by_index.get(tuple(index))

    def run_info(self, run_id: str) -> RunInfo:
        if run_id not in self._by_id:
            raise KeyError(f"no run {run_id!r} in {self.root}")
        return load_run(self.manifest, run_id)

    def touchstone(self, run_id: str) -> Touchstone:
        """S-parameters of one run. Raises FileNotFoundError naming the run if missing."""
        info = self.run_info(run_id)
        if info.sparams is None:
            raise FileNotFoundError(f"run {run_id}: no S-parameter file listed in run.json")
        if not info.sparams.is_file():
            raise FileNotFoundError(f"run {run_id}: S-parameter file missing: {info.sparams}")
        return read_touchstone(info.sparams)

    def sparams(self) -> SParamCube:
        """Load the S-parameters of every ``done`` run into one cube.

        Runs that are not ``done``, or whose file is missing, become NaN. All runs
        must share the same frequency points and port count.
        """
        shape = self.shape
        available = np.zeros(shape, dtype=bool)
        freq: np.ndarray | None = None
        cube: np.ndarray | None = None
        z0: float | None = None
        for run in self.runs:
            if run.status != "done":
                continue
            try:
                ts = self.touchstone(run.id)
            except FileNotFoundError:
                continue
            if freq is None:
                freq, z0 = ts.freq_hz, ts.z0_ohm
                cube = np.full((*shape, len(freq), ts.n_ports, ts.n_ports), np.nan + 0j)
            elif len(ts.freq_hz) != len(freq) or not np.allclose(ts.freq_hz, freq, rtol=1e-9):
                raise ValueError(f"run {run.id}: frequency points differ from the other runs")
            elif ts.n_ports != cube.shape[-1]:
                raise ValueError(f"run {run.id}: {ts.n_ports} ports, other runs differ")
            cube[run.index] = ts.s
            available[run.index] = True
        if freq is None:
            raise ValueError(f"{self.root}: no finished run with S-parameters")
        return SParamCube(freq_hz=freq, s=cube, available=available, z0_ohm=z0)
