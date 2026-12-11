# Test data

## `waveguide_sweep_2/`

Real output of `cst_macros/i_field_good_sweep.mcr` (CST 2026, frequency-domain solver),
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

## `waveguide_sweep_4/`

Real output of macro 0.1.3: a 2-D sweep, a × b = {3.76, 5.64, 7.52} × {1.88, 2.82, 3.76} mm
(9 runs), frequency-domain solver, E and H monitors at 60 and 65 GHz. The manifest has
`units.stl_length = "m"`.

To keep the folder small (2.4 MB instead of 211 MB):

- All `manifest.json`, `run.json`, `.s2p` and STL files are included.
- Field files: only `runs/r0000/efield_f60_1.txt` and `hfield_f60_1.txt`, thinned to
  12 × 10 × 24 like above. The other field files listed in `run.json` are **missing on
  purpose**. Readers must report a missing file clearly instead of crashing.
- User path shortened in `sweep.log` and STL headers.

Checks:

- The STL inner half-sizes equal a/2 and b/2, and the outer ones add the 0.5 mm wall.
- In every run except r0002, Ey/Hx at 60 GHz matches the TE10 wave impedance
  η₀/√(1−(f_c/f)²) within 0.1 %, e.g. 504.4 Ω vs 504.1 Ω for a = 3.76.
- **r0002 (a = b = 3.76, square guide):** |S21| at 60 GHz is only 0.017, and Ey/Hx
  does not match TE10. With a square cross-section, TE10 and TE01 have the same cutoff,
  so "mode 1" at the port is ambiguous. This is real CST behaviour, not a macro bug.
  Keep it as an edge case for plots (S21 dips are real data).
