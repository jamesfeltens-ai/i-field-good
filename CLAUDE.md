# CLAUDE.md

Guidance for Claude Code working in this repository.

## Project

**i-field-good** (working name) brings CST Microwave Studio E-field simulation results
(mmWave, e.g. E-band waveguide components) into Blender for high-quality visual
post-processing: cut planes, vector glyphs, volumes, and animated wave propagation, along with plots of S-Parameters in dB and Phase.

Results come from **parameter sweeps** (e.g. waveguide a- and b-side over an N_a × N_b
grid). A CST macro runs the sweep and exports S-parameters, STL and E-field per run;
the add-on browses the sweep. Interactive S-parameter plots (dB, phase) in Blender are
as important as the field visuals.

Owner: James. He works in the Claude web UI (claude.ai/code) only — no local Claude CLI.
He tests Blender/CST behaviour on his own machine and reports back.

## Architecture (hard rules)

1. **Core package `src/i_field_good/` must never import `bpy`.** Only numpy (+ stdlib).
   All parsing, data modelling and math live here and are tested with plain pytest.
2. **Blender add-on `blender_addon/i_field_good/`** is a thin layer: it converts core
   arrays into Blender objects, Geometry Nodes setups, materials and UI. No physics
   or parsing logic in the add-on.
3. **CST macros `cst_macros/`** run inside CST on the user's machine. Keep them
   self-contained; they cannot be executed in the cloud VM.
4. **Geometry Nodes groups are built in Python** (`builders/nodegroups.py`), not
   shipped as `.blend` assets, so they stay diffable and reviewable.
5. Add-on uses only Blender's bundled Python + numpy. No extra runtime dependencies.

## Repository layout

```
src/i_field_good/         core (no bpy)
  units.py                CST unit names -> SI factors
  model.py                FieldData: axes (x,y,z), E complex (nx,ny,nz,3), freq_hz, units
  sweep.py                SweepDataset: parameter axes, run table, S-parameter cube
  sparams.py              dB, phase (wrapped/unwrapped), group delay, slicing the cube
  plot.py                 plot layout math: traces, axis limits, ticks, pixel mapping
  io/manifest.py          manifest.json / run.json written by the CST macro
  io/touchstone.py        Touchstone .sNp parser
  io/cst_ascii.py         CST ASCII field export parser
  grid.py                 regular-grid detection, resampling, cropping, downsampling
  derived.py              |E|, dB, phase, instantaneous field
  cache.py                .npz cache of parsed data
blender_addon/i_field_good/ Blender extension (blender_manifest.toml); core is copied
                          in as subpackage `core/` by the build script (never commit it)
  operators/              sweep.py (reload, pins, markers), plots.py (plot windows, mouse)
  plots/                  S-parameter plot drawing (draw.py: gpu/blf, style.py: colours)
  builders/               points.py, slices.py, glyphs.py, volume.py, nodegroups.py (later)
  state.py                runtime-only state (loaded data, hover); props.py, ui.py
cst_macros/               CST-side sweep + export macro (i_field_good_sweep.mcr, WinWrap Basic)
docs/exchange-format.md   spec of the CST -> Blender sweep dataset
scripts/build_addon.py    bundles core into the installable add-on zip
tests/                    pytest; tests/data/ holds small sample exports
examples/
```

## Conventions

- **Naming:** the project is **i-field-good**. Python package / Blender extension id:
  `i_field_good` (no hyphens possible). Files and identifiers on disk use `i-field-good`
  (format `i-field-good-sweep`, `.i-field-good_cache/`). Never call it "blendwave"
  (earlier working name; only kept for reading old datasets and macro settings).

- **Exchange format:** a sweep dataset folder = `manifest.json` + one folder per run
  (Touchstone, STL, CST ASCII field). Spec: `docs/exchange-format.md`. The add-on
  converts ASCII once into `.npz` under `.i-field-good_cache/`. Bump `format_version`
  on any incompatible change.
- **E and H fields:** the macro can export both; everything downstream (parser,
  FieldData, Blender attributes, GN) must be generic over the quantity (`E_re`/`E_im`
  or `H_re`/`H_im`), not hard-coded to E.
- **CST macro:** locale-independent number I/O (`Str`/`Val`, never `CStr`/`CDbl`):
  James' Windows may use a decimal comma. Untested CST calls are listed in
  `cst_macros/README.md`; update that list when James confirms or fixes them.
- **Sweeps:** the S-parameter cube has shape `(*sweep_shape, n_freq, P, P)`, complex128,
  NaN for missing/failed runs. Sweep axes are generic (n-D), the current model uses (a, b).

- **Units:** core stores SI internally (m, Hz, V/m). Convert at the I/O boundary only.
  CST defaults to mm and GHz — read units from the file header / sidecar, never assume.
  Field and STL geometry must use the same scale factor in Blender.
- **Time convention:** time-harmonic, `e(t) = Re{E · e^{jωt}}`. With phase φ = ωt the
  instantaneous field is `Re(E)·cos φ − Im(E)·sin φ`. Use this everywhere (core and GN).
- **Field storage in Blender:** each point carries vector attributes `E_re` and `E_im`
  (plus scalar `E_mag`). Phase animation is computed in Geometry Nodes from these —
  never re-import data per frame.
- **CST ASCII parsing:** map columns from the header line, not by fixed position;
  column order differs between CST versions and export settings.
- **Arrays:** E has shape `(nx, ny, nz, 3)`, complex128 in core; cast to float32 only
  when writing to Blender. Use `foreach_set` for bulk attribute writes.
- Python ≥ 3.11, type hints on public functions, ruff for lint/format.
- Small, focused PRs — ideally one milestone step per PR, with a short description of
  what James should check in Blender/CST.

## Commands

```bash
pip install -e ".[dev]"          # core + pytest + ruff
pytest                           # core tests (no Blender needed)
ruff check . && ruff format .
pip install bpy==5.2.2           # optional: headless Blender; enables tests/test_addon.py
python scripts/build_addon.py    # -> dist/i_field_good-<version>.zip (also a CI artifact)
```

Visual results can't be judged in the cloud VM. When a change affects how things
look, say so in the PR and list what James should check.

## Testing

- Every parser/derived-quantity change needs a pytest test.
- Use the real sample exports in `tests/data/` (keep them small, a few MB max).
- Sanity checks worth keeping: max |E| matches the value CST reports; grid extents
  match the STL bounding box after unit conversion.

## Milestones

Order changed (Dec 2026): the CST macro comes first so real data exists early,
and S-parameter plots in Blender are as important as the E-field.

| #  | Goal                                                                  | Status |
|----|-----------------------------------------------------------------------|--------|
| M0 | Skeleton, pyproject, pytest/ruff, CI, exchange-format spec            | done   |
| M1 | CST macro: (a, b) grid sweep, per-run export of Touchstone, STL, E/H field, manifest; resumable; dialog UI | done (time domain, box, resume, STOP untested) |
| M2 | Core: manifest + Touchstone reader, SweepDataset, S cube, dB/phase    | done (no .npz cache yet: 9 Touchstone files parse in ms) |
| M3 | Blender plot editor: \|S\| dB and phase vs f, pick (a, b), overlay runs, markers | in progress (awaiting James' test) |
| M4 | Plot editor II: S vs a / b at fixed f, (a, b) heatmap at fixed f, export PNG/CSV | todo   |
| M5 | E-field parser + FieldData; Blender import of point cloud + STL for selected run, \|E\| colouring | todo   |
| M6 | Cut planes with colormap, linear/dB scale; plot ↔ field link (selected run/freq) | todo   |
| M7 | Phase animation in Geometry Nodes                                     | todo   |
| M8 | Arrow glyphs, volumes / isosurfaces (Blender 5.x volume grid nodes)   | todo   |
| M9 | Render presets (camera, lights, materials), plots as renderable geometry | todo   |

Update the status column as milestones land.

## Versions

- CST Studio Suite 2026
- Blender 5.2.2 (extension format, `blender_manifest.toml`)

## Open items

- Models: 2 ports, first mode only. Sweep parameters, solver, field monitors (E/H,
  several frequencies), field grid and box are chosen in the macro dialog.
- Fields are exported for every run (decided Dec 2026); revisit if disk use hurts.
- STL: all solids, one file each.
- Plot editor (decided Dec 2026): one S_ij per plot, opened as a pane of the main window
  (separate window optional), dB above phase; sweep parameters picked with sliders that
  snap to the simulated values; phase wrapped
  by default; matplotlib look for now (gruvbox theme maybe later).
- Sample datasets: `tests/data/waveguide_sweep_2/` (1-D sweep, 3 runs) and
  `tests/data/waveguide_sweep_4/` (2-D 3×3 sweep, E/H at 60/65 GHz, most field files
  left out). See `tests/data/README.md`.
- Macro features tested in CST: 1-D and 2-D sweeps, E and H fields, several frequencies,
  frequency-domain solver. Not yet tested: time-domain solver, export box, resume after
  interruption, STOP file.
