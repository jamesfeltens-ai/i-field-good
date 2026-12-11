import json
import shutil

import numpy as np
import pytest

from i_field_good.sparams import nearest_freq_index, s_ij
from i_field_good.sweep import SweepDataset


def test_cube_2d(sweep2d):
    ds = SweepDataset.open(sweep2d)
    assert ds.parameter_names == ["a", "b"]
    np.testing.assert_allclose(ds.axis_values("b"), [1.88, 2.82, 3.76])
    cube = ds.sparams()
    assert cube.s.shape == (3, 3, 1001, 2, 2)
    assert cube.available.all()
    assert cube.z0_ohm is None
    k = nearest_freq_index(cube.freq_hz, 60e9)
    s21 = np.abs(s_ij(cube.s, 2, 1)[..., k])
    # Every guide transmits fully, except the square one (a = b = 3.76, run r0002):
    # TE10 and TE01 are degenerate there and the port mode is ambiguous.
    assert s21[0, 2] == pytest.approx(0.0167, abs=5e-4)
    mask = np.ones((3, 3), bool)
    mask[0, 2] = False
    assert np.all(s21[mask] > 0.999)


def test_cube_matches_single_file(sweep1d):
    ds = SweepDataset.open(sweep1d)
    cube = ds.sparams()
    ts = ds.touchstone("r0001")
    np.testing.assert_array_equal(cube.s[1], ts.s)
    np.testing.assert_array_equal(cube.freq_hz, ts.freq_hz)


def test_run_lookup(sweep2d):
    ds = SweepDataset.open(sweep2d)
    assert ds.run_at((2, 1)).id == "r0007"
    assert ds.run_at((5, 5)) is None
    with pytest.raises(KeyError):
        ds.run_info("r9999")


def test_failed_and_missing_runs_are_nan(tmp_path, sweep2d):
    d = tmp_path / "ds"
    shutil.copytree(sweep2d, d)
    data = json.loads((d / "manifest.json").read_text())
    data["runs"][4]["status"] = "failed"  # r0004 = index (1, 1)
    (d / "manifest.json").write_text(json.dumps(data))
    (d / "runs/r0008/sparams.s2p").unlink()  # index (2, 2)

    ds = SweepDataset.open(d)
    cube = ds.sparams()
    assert not cube.available[1, 1]
    assert not cube.available[2, 2]
    assert cube.available.sum() == 7
    assert np.isnan(cube.s[1, 1]).all()
    assert np.isnan(cube.s[2, 2]).all()
    assert not np.isnan(cube.s[0, 0]).any()
    with pytest.raises(FileNotFoundError, match="r0008"):
        ds.touchstone("r0008")


def test_no_finished_runs(tmp_path, sweep1d):
    d = tmp_path / "ds"
    shutil.copytree(sweep1d, d)
    data = json.loads((d / "manifest.json").read_text())
    for r in data["runs"]:
        r["status"] = "pending"
    (d / "manifest.json").write_text(json.dumps(data))
    with pytest.raises(ValueError, match="no finished run"):
        SweepDataset.open(d).sparams()
