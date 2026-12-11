# CST → Blender exchange format (draft v1)

Status: **proposal**, to be confirmed once the first real export from CST 2026 exists.

## Decision

A **sweep dataset** is a plain folder: one JSON manifest plus one sub-folder per
simulation run, each holding files in formats CST can write natively.

```
<dataset>/
  manifest.json            sweep definition, units, run table (written by the macro)
  runs/
    r0000/
      run.json             parameter values, status, timings, warnings for this run
      sparams.s2p          Touchstone, Re/Im, Hz, per-port reference impedance
      model.stl            geometry of this run (changes with a, b)
      efield_<mon>.txt     CST ASCII 3D export, regular grid, Re/Im of Ex, Ey, Ez
    r0001/
    ...
  .blendwave_cache/        written by the add-on, never by CST; safe to delete
    sparams.npz            all runs packed: S[i_a, i_b, f, out_port, in_port]
    r0000_efield_<mon>.npz parsed field per run, loaded on demand
```

### Why this and not something else

| Option | Verdict |
|--------|---------|
| **HDF5** | Best for big arrays, but Blender's Python has no `h5py`, and installing it breaks rule 5. Rejected. |
| **One big binary file written by the macro** | CST macros are VBA-like BASIC, so writing `.npy`/`.npz` or binary from them is fragile and hard to debug. Rejected. |
| **CST's own Python API (`cst.results`)** | Good for 1D results; 3D field access is limited and depends on the CST version. Could be a later improvement; not the base. |
| **Native CST exports + JSON manifest** (chosen) | Each file comes from a built-in CST exporter (Touchstone, STL, ASCII field), so it can be checked by hand. The manifest is the only custom file, and JSON is easy to write from the macro and to read with stdlib `json`. A crashed sweep can resume. |

ASCII is slow to parse and large, so the add-on converts it **once** to
`.npz` (numpy only) in `.blendwave_cache/`. Later loads are fast. Converting
happens in the core (`src/blendwave/`), so it is tested with plain pytest.

## manifest.json

```json
{
  "format": "blendwave-sweep",
  "format_version": 1,
  "created": "2026-12-11T14:03:00",
  "cst_version": "2026",
  "project": "wr12_waveguide.cst",
  "units": {"length": "mm", "frequency": "GHz"},
  "parameters": [
    {"name": "a", "values": [2.8, 3.0, 3.2, 3.4]},
    {"name": "b", "values": [1.2, 1.4, 1.6]}
  ],
  "frequency_range": [60.0, 90.0],
  "ports": [1, 2],
  "field_monitors": [
    {"name": "e-field (f=75)", "frequency": 75.0, "file": "efield_f75.txt"}
  ],
  "field_grid": {"nx": 60, "ny": 30, "nz": 120},
  "runs": [
    {"id": "r0000", "index": [0, 0], "values": {"a": 2.8, "b": 1.2}, "status": "done"},
    {"id": "r0001", "index": [0, 1], "values": {"a": 2.8, "b": 1.4}, "status": "failed"}
  ]
}
```

Rules:

- `parameters` lists the sweep axes in order. The full grid has
  `len(values_a) × len(values_b)` runs; `index` is the position on each axis.
  The format allows any number of axes (1 to n), not only two.
- Values are in the units given in `units` (CST model units). The core converts
  them to SI.
- Run folders are named by a counter (`r0000`), not by parameter values, so
  float formatting never ends up in paths.
- `status` is `pending | done | failed`. The macro rewrites the manifest after each
  run, so an interrupted sweep can be resumed and partial data is still readable.
- Missing or failed runs appear as NaN in the packed S-parameter cube.

## Per-run files

- **Touchstone** (`.sNp`, version 1, `# HZ S RI R 50`, or v2 with per-port
  impedances). It's a standard, carries its own frequency unit, and other tools
  read it too.
- **STL**: exported in model units; the scale comes from `manifest.units.length`.
- **E-field ASCII**: CST 2026 export on a fixed-number grid (`nx × ny × nz`)
  with columns `x y z ExRe ExIm EyRe EyIm EzRe EzIm`. The parser maps columns
  by header name, never by position. The grid extents may differ between runs
  because the geometry changes, so axes are stored per run.

## Open points

- Should every run export a field, or only selected runs? Fields dominate disk use:
  at 60×30×120 points one ASCII export is ~20 MB, and 10×10 runs make that ~2 GB.
- One field monitor frequency or several per run?
- Exact menu or VBA objects for the CST 2026 ASCII export are to be confirmed
  in James' install.
