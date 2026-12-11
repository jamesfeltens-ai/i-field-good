"""Reader for ``manifest.json`` and ``run.json`` of a sweep dataset.

See ``docs/exchange-format.md``. Parameter values stay in the units CST shows
(a sweep parameter may be a length, an angle or unitless); frequencies are
converted to Hz and lengths get an explicit factor to metres.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from ..units import freq_to_hz, length_to_m

FORMAT_NAME = "i-field-good-sweep"
LEGACY_FORMAT_NAMES = {"blendwave-sweep"}  # macro <= 0.1.3, before the rename
SUPPORTED_VERSIONS = {1}
RUN_STATUSES = {"pending", "running", "done", "failed"}


@dataclass(frozen=True)
class SweepParameter:
    name: str
    values: np.ndarray
    """Values as in CST (model units), shape ``(n,)``."""


@dataclass(frozen=True)
class FieldMonitor:
    quantity: str
    """``"E"`` or ``"H"``."""
    name: str
    freq_hz: float


@dataclass(frozen=True)
class FieldGrid:
    nx: int
    ny: int
    nz: int
    box_m: tuple[float, float, float, float, float, float] | None
    """``(xmin, xmax, ymin, ymax, zmin, zmax)`` in metres, or ``None`` for the whole domain."""


@dataclass(frozen=True)
class RunEntry:
    """One row of the manifest's run table."""

    id: str
    index: tuple[int, ...]
    values: dict[str, float]
    status: str


@dataclass(frozen=True)
class GeometryFile:
    solid: str
    material: str
    path: Path


@dataclass(frozen=True)
class FieldFile:
    quantity: str
    monitor: str
    freq_hz: float
    excitation: str
    path: Path


@dataclass
class RunInfo:
    """Contents of one ``runs/<id>/run.json``. Paths are absolute."""

    id: str
    status: str
    directory: Path
    sparams: Path | None
    geometry: list[GeometryFile] = field(default_factory=list)
    fields: list[FieldFile] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    duration_s: float | None = None


@dataclass
class Manifest:
    root: Path
    """Dataset folder (the one holding ``manifest.json``)."""
    format_version: int
    project: str
    solver: str
    length_unit: str
    freq_unit: str
    stl_length_unit: str
    parameters: list[SweepParameter]
    monitors: list[FieldMonitor]
    field_grid: FieldGrid | None
    runs: list[RunEntry]
    raw: dict[str, Any] = field(repr=False)

    @property
    def length_to_m(self) -> float:
        """Factor from model length units (field coordinates) to metres."""
        return length_to_m(self.length_unit)

    @property
    def stl_to_m(self) -> float:
        """Factor from STL coordinates to metres."""
        return length_to_m(self.stl_length_unit)

    @property
    def shape(self) -> tuple[int, ...]:
        """Sweep shape, one entry per parameter."""
        return tuple(len(p.values) for p in self.parameters)

    def run_dir(self, run_id: str) -> Path:
        return self.root / "runs" / run_id


def load_manifest(path: str | Path) -> Manifest:
    """Load a dataset's manifest. ``path`` is the dataset folder or ``manifest.json``."""
    path = Path(path)
    if path.name != "manifest.json":
        path = path / "manifest.json"
    if not path.is_file():
        raise FileNotFoundError(
            f"No manifest.json in {path.parent}. "
            "Choose the dataset folder the CST macro wrote (it holds manifest.json and runs/)."
        )
    data = json.loads(path.read_text(encoding="utf-8"))

    if data.get("format") not in {FORMAT_NAME, *LEGACY_FORMAT_NAMES}:
        raise ValueError(f"{path}: not an {FORMAT_NAME} manifest")
    version = data.get("format_version")
    if version not in SUPPORTED_VERSIONS:
        raise ValueError(f"{path}: format_version {version} is not supported")

    units = data.get("units", {})
    length_unit = units.get("length", "mm")
    freq_unit = units.get("frequency", "GHz")
    # Macro 0.1.1 did not record it; CST's STL export with ScaleToUnit writes metres.
    stl_unit = units.get("stl_length", "m")
    f_scale = freq_to_hz(freq_unit)
    l_scale = length_to_m(length_unit)
    length_to_m(stl_unit)  # validate early

    parameters = [
        SweepParameter(p["name"], np.asarray(p["values"], dtype=np.float64))
        for p in data["parameters"]
    ]
    if not parameters:
        raise ValueError(f"{path}: no sweep parameters")
    monitors = [
        FieldMonitor(m["quantity"], m["name"], float(m["frequency"]) * f_scale)
        for m in data.get("field_monitors", [])
    ]
    grid = None
    if g := data.get("field_grid"):
        box = g.get("box")
        grid = FieldGrid(
            int(g["nx"]),
            int(g["ny"]),
            int(g["nz"]),
            tuple(float(v) * l_scale for v in box) if box else None,
        )

    shape = tuple(len(p.values) for p in parameters)
    runs = []
    for r in data["runs"]:
        index = tuple(int(i) for i in r["index"])
        if len(index) != len(shape) or any(
            not 0 <= i < n for i, n in zip(index, shape, strict=True)
        ):
            raise ValueError(f"{path}: run {r['id']} has index {index} outside sweep {shape}")
        status = r.get("status", "pending")
        if status not in RUN_STATUSES:
            raise ValueError(f"{path}: run {r['id']} has unknown status {status!r}")
        runs.append(RunEntry(r["id"], index, dict(r.get("values", {})), status))

    return Manifest(
        root=path.parent,
        format_version=version,
        project=data.get("project", ""),
        solver=data.get("solver", ""),
        length_unit=length_unit,
        freq_unit=freq_unit,
        stl_length_unit=stl_unit,
        parameters=parameters,
        monitors=monitors,
        field_grid=grid,
        runs=runs,
        raw=data,
    )


def load_run(manifest: Manifest, run_id: str) -> RunInfo:
    """Load ``runs/<run_id>/run.json``. Listed files are not checked for existence here."""
    d = manifest.run_dir(run_id)
    data = json.loads((d / "run.json").read_text(encoding="utf-8"))
    f_scale = freq_to_hz(manifest.freq_unit)
    files = data.get("files", {})
    sp = files.get("sparams")
    return RunInfo(
        id=data.get("id", run_id),
        status=data.get("status", "pending"),
        directory=d,
        sparams=d / sp if sp else None,
        geometry=[
            GeometryFile(g["solid"], g.get("material", ""), d / g["file"])
            for g in files.get("geometry", [])
        ],
        fields=[
            FieldFile(
                f["quantity"],
                f["monitor"],
                float(f["frequency"]) * f_scale,
                str(f.get("excitation", "")),
                d / f["file"],
            )
            for f in files.get("fields", [])
        ],
        warnings=list(data.get("warnings", [])),
        duration_s=data.get("duration_s"),
    )
