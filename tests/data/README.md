# Test data

## `waveguide_sweep_2/`

Real output of `cst_macros/blendwave_sweep.mcr` (CST 2026, frequency-domain solver),
written by macro 0.1.1 on 2026-12-11. The model is a straight rectangular waveguide
(PEC wall 0.5 mm, b = 1.88 mm, length 10 mm, 2 ports). The sweep covers `a` = 3.75,
3.755 and 3.76 mm, with an E-field monitor at 60 GHz.

What was changed from the original export:

- **Field files are thinned out.** The original grid is 60 × 30 × 120 points
  (33 MB per file). These files keep every 5th x, every 3rd y and every 5th z
  line, which gives 12 × 10 × 24 points. Header and data lines are copied
  unchanged, and x still varies fastest. `manifest.json` still says 60 × 30 × 120,
  because that describes the original export.
- **User path shortened** in `sweep.log` and the STL headers (`C:\...\`).

`manifest.json` has no `units.stl_length`, because macro 0.1.1 didn't write it.
These STL files are in metres (`ScaleToUnit True`), so readers should default to
`"m"` when the key is missing.

Reference values from the **full** field files, for sanity checks (max |E| in V/m,
position in mm):

| run  | a [mm] | excitation 1 | excitation 2 | at (x, y, z) |
|------|--------|--------------|--------------|--------------|
| r0000 | 3.75  | 12862.4 | 12863.5 | (-0.0614, -0.6491, 0.3263) |
| r0001 | 3.755 | 12745.2 | 12744.8 | (0.0615, -0.6491, 0.4313) |
| r0002 | 3.76  | 12780.4 | 12777.5 | (-0.0615, -0.2782, 9.9888) |

Other checks worth keeping:

- At 60 GHz, |S21| is 1.000000 in every run.
- The S21 phase moves from −177.27° (r0000) to −178.40° (r0002).
- The STL inner half-width equals a/2, and the outer half-width equals a/2 + 0.5 mm.
