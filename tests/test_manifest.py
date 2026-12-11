import json
import shutil

import numpy as np
import pytest

from i_field_good.io.manifest import load_manifest, load_run


def test_2d_manifest(sweep2d):
    m = load_manifest(sweep2d)
    assert m.root == sweep2d
    assert m.shape == (3, 3)
    assert [p.name for p in m.parameters] == ["a", "b"]
    np.testing.assert_allclose(m.parameters[0].values, [3.76, 5.64, 7.52])
    np.testing.assert_allclose(m.parameters[1].values, [1.88, 2.82, 3.76])
    assert m.length_to_m == 1e-3
    assert m.stl_length_unit == "m"
    assert m.solver == "frequency_domain"
    assert [(f.quantity, f.freq_hz) for f in m.monitors] == [
        ("E", 60e9),
        ("H", 60e9),
        ("E", 65e9),
        ("H", 65e9),
    ]
    assert (m.field_grid.nx, m.field_grid.ny, m.field_grid.nz) == (60, 30, 120)
    assert m.field_grid.box_m is None
    assert len(m.runs) == 9
    r = m.runs[5]
    assert (r.id, r.index, r.values, r.status) == ("r0005", (1, 2), {"a": 5.64, "b": 3.76}, "done")


def test_new_and_legacy_format_names(tmp_path, sweep2d):
    # The real samples were written before the rename and say "blendwave-sweep".
    assert load_manifest(sweep2d).raw["format"] == "blendwave-sweep"
    d = _copy_with_manifest(
        sweep2d, tmp_path / "ds", lambda d: d.update(format="i-field-good-sweep")
    )
    assert load_manifest(d).shape == (3, 3)


def test_stl_unit_defaults_to_metres(sweep1d):
    # Written by macro 0.1.1, before units.stl_length existed.
    m = load_manifest(sweep1d / "manifest.json")
    assert "stl_length" not in m.raw["units"]
    assert m.stl_to_m == 1.0
    assert m.shape == (3,)


def test_run_json(sweep2d):
    m = load_manifest(sweep2d)
    info = load_run(m, "r0000")
    assert info.status == "done"
    assert info.sparams == sweep2d / "runs/r0000/sparams.s2p"
    assert info.geometry[0].solid == "waveguide:waveguide_shell"
    assert info.geometry[0].material == "PEC"
    assert info.geometry[0].path.is_file()
    assert len(info.fields) == 8
    f = info.fields[0]
    assert (f.quantity, f.freq_hz, f.excitation) == ("E", 60e9, "1")
    assert f.path.name == "efield_f60_1.txt"
    assert f.path.is_file()
    # The sample keeps only two field files; the rest are listed but missing on purpose.
    assert not (sweep2d / "runs/r0000/efield_f65_1.txt").exists()


def _copy_with_manifest(src, dst, change):
    shutil.copytree(src, dst)
    data = json.loads((dst / "manifest.json").read_text())
    change(data)
    (dst / "manifest.json").write_text(json.dumps(data))
    return dst


@pytest.mark.parametrize(
    ("change", "msg"),
    [
        (lambda d: d.update(format="other"), "not an i-field-good-sweep"),
        (lambda d: d.update(format_version=99), "not supported"),
        (lambda d: d["runs"][0].update(index=[5, 0]), "outside sweep"),
        (lambda d: d["runs"][0].update(status="weird"), "unknown status"),
        (lambda d: d["units"].update(length="furlong"), "unknown length unit"),
    ],
)
def test_bad_manifest(tmp_path, sweep2d, change, msg):
    d = _copy_with_manifest(sweep2d, tmp_path / "ds", change)
    with pytest.raises(ValueError, match=msg):
        load_manifest(d)


def test_missing_manifest_message(tmp_path):
    with pytest.raises(
        FileNotFoundError, match=r"No manifest\.json in .*Choose the dataset folder"
    ):
        load_manifest(tmp_path)
