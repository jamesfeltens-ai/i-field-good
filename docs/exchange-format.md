# CST → Blender exchange format (draft v1)

Format name `i-field-good-sweep`; datasets from macro 0.1.3 and older say
`blendwave-sweep` (the project's earlier working name) and are read the same way.

Status: **draft**, written by `cst_macros/i_field_good_sweep.mcr` v0.1.4; to be confirmed
once the first real export from CST 2026 exists.

## Decision

A **sweep dataset** is a plain folder: one JSON manifest plus one sub-folder per
simulation run, each holding files in formats CST can write natively.

```
<project>_<dataset>/       created next to the .cst file
  manifest.json            sweep definition, units, run table (written by the macro)
  sweep_signature.txt      settings fingerprint, used to refuse resuming with other settings
  sweep.log                human-readable log
  runs/
    r0000/
      run.json             parameter values, status, timings, file list, warnings
      sparams.s2p          Touchstone (2 ports, first mode)
      geometry/
        component1_solid1.stl   one STL per solid (changes with a, b)
      efield_f75_1.txt     CST ASCII 3D export: E, f = 75, excitation port 1
      efield_f75_2.txt     ... excitation port 2 (time domain excites each port)
      hfield_f75_1.txt     H-field, same layout as E
    r0001/
    ...
  .i-field-good_cache/        written by the add-on, never by CST; safe to delete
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
`.npz` (numpy only) in `.i-field-good_cache/`. Later loads are fast. Converting
happens in the core (`src/i_field_good/`), so it is tested with plain pytest.

## manifest.json

```json
{
  "format": "i-field-good-sweep",
  "format_version": 1,
  "macro_version": "0.1.0",
  "updated": "2026-12-11T14:03:00",
  "project": "wr12_waveguide.cst",
  "units": {"length": "mm", "frequency": "GHz", "stl_length": "m"},
  "solver": "time_domain",
  "parameters": [
    {"name": "a", "values": [2.8, 3, 3.2, 3.4]},
    {"name": "b", "values": [1.2, 1.4, 1.6]}
  ],
  "field_monitors": [
    {"quantity": "E", "name": "e-field (f=75)", "frequency": 75},
    {"quantity": "H", "name": "h-field (f=75)", "frequency": 75}
  ],
  "field_grid": {"mode": "fixed_number", "nx": 60, "ny": 30, "nz": 120, "box": null},
  "runs": [
    {"id": "r0000", "index": [0, 0], "values": {"a": 2.8, "b": 1.2}, "status": "done"},
    {"id": "r0001", "index": [0, 1], "values": {"a": 2.8, "b": 1.4}, "status": "failed"}
  ]
}
```

`field_grid.box` is `null` for the whole domain, or `[xmin, xmax, ymin, ymax, zmin, zmax]`
in model units. `field_monitors` and `field_grid` are empty / `null` when no field is
exported. Frequency range and port count are not in the manifest; they come from the
Touchstone files.

## run.json

```json
{
  "id": "r0000",
  "index": [0, 0],
  "values": {"a": 2.8, "b": 1.2},
  "status": "done",
  "started": "2026-12-11T14:03:05",
  "finished": "2026-12-11T14:09:41",
  "duration_s": 396,
  "files": {
    "sparams": "sparams.s2p",
    "geometry": [
      {"solid": "component1:solid1", "material": "PEC", "file": "geometry/component1_solid1.stl"}
    ],
    "fields": [
      {"quantity": "E", "monitor": "e-field (f=75)", "frequency": 75, "excitation": "1",
       "tree_item": "2D/3D Results\\E-Field\\e-field (f=75) [1]", "file": "efield_f75_1.txt"}
    ]
  },
  "warnings": []
}
```

Readers take file names from `files`, never by guessing them.

Rules:

- `parameters` lists the sweep axes in order. The full grid has
  `len(values_a) × len(values_b)` runs; `index` is the position on each axis.
  The format allows any number of axes (1 to n), not only two.
- Values are exactly as in CST's parameter list. The core keeps them unconverted,
  because a parameter can be a length, an angle or unitless. Frequencies, field
  coordinates and STL coordinates *are* converted to SI using `units`.
- Run folders are named by a counter (`r0000`), not by parameter values, so
  float formatting never ends up in paths.
- `status` is `pending | running | done | failed`. `running` in a `run.json` means the
  macro was interrupted during that run. The macro rewrites the manifest after each
  run, so an interrupted sweep can be resumed and partial data is still readable.
- Missing or failed runs appear as NaN in the packed S-parameter cube.

## Per-run files

- **Touchstone** (`.s2p` for the current 2-port models). Normalised to the port
  impedance (CST's `Renormalize False`). The reader takes frequency unit, format
  (RI / MA / DB) and reference impedance from the `#` option line; nothing is assumed.
  Note: CST still writes `R 50` in the option line and says in a comment
  (`! S-Parameters are not renormalized. Unphysical impedance of 50 ...`) that the
  value is meaningless. The reader must not renormalise to 50 Ω.
- **STL**: one file per solid, ASCII STL. CST's `ScaleToUnit True` writes it in
  **metres**, not model units (confirmed with CST 2026); the unit is recorded in
  `manifest.units.stl_length`. Readers use that, never `units.length`, for STL.
  Datasets from macro 0.1.1 lack the key; treat a missing `stl_length` as `"m"`. The material per solid is in `run.json`,
  so Blender can style metal and dielectric differently.
- **Field ASCII** (E and H handled the same way): CST 2026 export on a fixed-number
  grid (`nx × ny × nz`) with columns such as `x y z ExRe ExIm EyRe EyIm EzRe EzIm`
  (`Hx…` for H). The parser maps columns by header name, never by position. The grid
  extents may differ between runs because the geometry changes, so axes are stored
  per run. One file per monitor and excitation.

## Open points

- Disk use: fields are exported for every run. At 60×30×120 points one ASCII export
  is ~20 MB; with 2 excitations, E and H, and 10×10 runs that is ~8 GB. Fine for now;
  revisit if sweeps get large (e.g. export fields only for selected runs).
- Exact VBA objects for the CST 2026 exports are to be confirmed in James' install
  (list in `cst_macros/README.md`).
