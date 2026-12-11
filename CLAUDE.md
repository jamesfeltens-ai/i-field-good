# CLAUDE.md

Guidance for Claude Code working in this repository.

## Project

**i-field-good** (working name) brings CST Microwave Studio E-field simulation results
(mmWave, e.g. E-band waveguide components) into Blender for high-quality visual
post-processing: cut planes, vector glyphs, volumes, and animated wave propagation, along with plots of S-Parameters in dB and Phase.

Owner: James. He works in the Claude web UI (claude.ai/code) only — no local Claude CLI.
He tests Blender/CST behaviour on his own machine and reports back.

## Architecture (hard rules)

1. **Core package `src/blendwave/` must never import `bpy`.** Only numpy (+ stdlib).
   All parsing, data modelling and math live here and are tested with plain pytest.
2. **Blender add-on `blender_addon/blendwave/`** is a thin layer: it converts core
   arrays into Blender objects, Geometry Nodes setups, materials and UI. No physics
   or parsing logic in the add-on.
3. **CST macros `cst_macros/`** run inside CST on the user's machine. Keep them
   self-contained; they cannot be executed in the cloud VM.
4. **Geometry Nodes groups are built in Python** (`builders/nodegroups.py`), not
   shipped as `.blend` assets, so they stay diffable and reviewable.
5. Add-on uses only Blender's bundled Python + numpy. No extra runtime dependencies.

## Repository layout

```
src/blendwave/            core (no bpy)
  model.py                FieldData: axes (x,y,z), E complex (nx,ny,nz,3), freq_hz, units
  io/cst_ascii.py         CST ASCII field export parser
  io/metadata.py          JSON sidecar written by the CST macro
  grid.py                 regular-grid detection, resampling, cropping, downsampling
  derived.py              |E|, dB, phase, instantaneous field
  cache.py                .npz cache of parsed data
blender_addon/blendwave/  Blender extension (blender_manifest.toml)
  operators/              import_field.py, import_geometry.py
  builders/               points.py, slices.py, glyphs.py, volume.py, nodegroups.py
  props.py, ui.py
cst_macros/               CST-side export helpers
scripts/build_addon.py    bundles core into the installable add-on zip
tests/                    pytest; tests/data/ holds small sample exports
examples/
```

## Conventions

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
pip install bpy                  # optional: headless Blender module for add-on smoke tests
python scripts/build_addon.py    # -> dist/blendwave-<version>.zip
```

Visual results can't be judged in the cloud VM. When a change affects how things
look, say so in the PR and list what James should check.

## Testing

- Every parser/derived-quantity change needs a pytest test.
- Use the real sample exports in `tests/data/` (keep them small, a few MB max).
- Sanity checks worth keeping: max |E| matches the value CST reports; grid extents
  match the STL bounding box after unit conversion.

## Milestones

| #  | Goal                                                        | Status |
|----|-------------------------------------------------------------|--------|
| M0 | Skeleton, pyproject, pytest/ruff, CI, sample data           | todo   |
| M1 | CST ASCII parser + FieldData + derived quantities           | todo   |
| M2 | Blender import: point cloud + STL, \|E\| colouring          | todo   |
| M3 | Cut planes with colormap, linear/dB scale                   | todo   |
| M4 | Phase animation in Geometry Nodes                           | todo   |
| M5 | Arrow glyphs, volumes / isosurfaces                         | todo   |
| M6 | CST export macro, render presets (camera, lights, materials)| todo   |

Update the status column as milestones land.

## Open items

- Target Blender version: TODO (extension format requires ≥ 4.2)
- CST version: TODO
- Sample data: one E-field monitor (ASCII export, coarse grid) + STL of the geometry,
  to be added to `tests/data/`
