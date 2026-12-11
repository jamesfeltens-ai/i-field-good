# CST macros

## `i_field_good_sweep.mcr`: sweep and export

Runs a sweep over one or two model parameters. For every run it exports
S-parameters (Touchstone), every solid as STL, and E- and/or H-field monitors
as ASCII. The result is a dataset folder next to the `.cst` file, in the format
described in [`docs/exchange-format.md`](../docs/exchange-format.md).

### Running it

1. Save the CST project.
2. Open `i_field_good_sweep.mcr` in CST's macro editor (CST only opens `.mcr` and
   `.mcs` files) and press **Run (F5)**. No copy-pasting needed.
3. Fill in the dialog:
   - **Sweep parameters:** pick parameter 1 (and optionally 2) from the project's
     parameter list. Give start, stop and number of points. Values use the
     project units. With 1 point, start and stop must be equal.
   - **Solver:** time domain or frequency domain. If it differs from the
     project's current solver, the macro switches it (one history entry).
   - **Field export:** tick E and/or H and list the frequencies, separated by
     `;` (e.g. `75; 80`). For each frequency and quantity, the macro uses the
     monitor named `e-field (f=75)` or `h-field (f=75)`. If that monitor doesn't
     exist, the macro creates it (one history entry each). Grid points set the
     number of samples per axis. Tick the box option to export only part of
     the domain.
   - **Dataset name:** output goes to `<project>_<name>\` next to the `.cst` file.
   - **Test: one run only:** does just the first unfinished run. Leave this on
     for the first try.
4. Confirm the summary box. CST then rebuilds, solves and exports run by run.

Settings are saved in `<project>_i-field-good.ini` next to the `.cst` file and are
filled in again the next time.

- **Resume:** run the macro again with the same settings and dataset name.
  Finished runs are skipped.
- **Stop early:** put a file named `STOP` (or `STOP.txt`) into the dataset
  folder. The macro finishes the current run and stops.
- **Log:** `sweep.log` in the dataset folder, also shown in CST's message window.

At the end, the parameters are set back to their original values.

### First test: what to check and send back

The macro has not been run in CST yet. Several CST calls in it are written
from the documentation and need confirming. Please run it once in test mode on
a small model and send back:

1. Did the dialog open and look sensible (parameter list filled, layout OK)?
2. The **output folder listing** (`dir /s` in the dataset folder, or a screenshot).
3. **`sweep.log`** and **`runs\r0000\run.json`**.
4. The **first ~15 lines** of one field file (`efield_*.txt`) and of `sparams.s2p`.
5. Whether the STL files line up with the model when imported back into CST
   or Blender (units!).
6. Any error box, with its exact text and the line number the editor shows.

Status of the CST calls, from James' tests (CST 2026, macros 0.1.0 and 0.1.1; 2-D sweep with E/H at 60 and 65 GHz):

| What | Call used | Status |
|------|-----------|--------|
| project folder | `GetProjectPath("Project")` → path without `.cst` | works |
| units | `Units.GetGeometryUnit`, `Units.GetFrequencyUnit` | works (mm, GHz) |
| parameter list | `GetNumberOfParameters`, `GetParameterName(i)` | works |
| monitor creation | `AddToHistory` with `Monitor ... .Create` | works |
| solver run | `FDSolver.Start` | works; `Solver.Start` (time domain) untested |
| Touchstone | `TOUCHSTONE.Write` (adds `.s2p`, writes MA format, GHz) | works |
| solids | `Solid.GetNumberOfShapes`, `Solid.GetNameOfShapeFromIndex` | works |
| STL | `STL.Write` with `.Component` + `.Name` (not `.Name "comp:solid"`, which gives "Invalid shape name") | works (0.1.1); ASCII STL in **metres** with `.ScaleToUnit True` |
| field results | `Resulttree.GetFirstChildName` / `GetNextItemName` | works (finds `[1]`, `[2]`), E and H |
| field export | `ASCIIExport`, `.Mode "FixedNumber"`, `.StepX/Y/Z` = point counts | works (60×30×120 grid, x fastest) |
| field box | `.UseSubvolume`, `.SetSubvolume` | untested |
| 2-parameter sweep | `StoreDoubleParameter` ×2 + `RebuildOnParametricChange` | works (3×3 runs) |
