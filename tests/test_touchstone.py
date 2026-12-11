import numpy as np
import pytest

from i_field_good.io.touchstone import read_touchstone


def test_real_cst_file(sweep1d):
    ts = read_touchstone(sweep1d / "runs/r0000/sparams.s2p")
    assert ts.n_ports == 2
    assert ts.s.shape == (1001, 2, 2)
    assert ts.freq_hz[0] == pytest.approx(50e9)
    assert ts.freq_hz[-1] == pytest.approx(70e9)
    assert ts.data_format == "MA"
    # CST: "S-Parameters are not renormalized. Unphysical impedance of 50 ..."
    assert ts.z0_ohm is None
    assert ts.parameters == {"wall": 0.5, "h": 10.0, "b": 1.88, "a": 3.75}
    assert ts.port_labels[1].startswith("CST MWS port 1")

    # First data line: 50  S11 5.07785073e-05 -59.2177847  S21 1 -0.668431717
    #                      S12 0.99993674 -0.662685332  S22 7.51685852e-05 -140.879547
    s0 = ts.s[0]
    assert abs(s0[0, 0]) == pytest.approx(5.07785073e-05)
    assert np.rad2deg(np.angle(s0[0, 0])) == pytest.approx(-59.2177847)
    assert abs(s0[1, 0]) == pytest.approx(1.0)  # S21
    assert np.rad2deg(np.angle(s0[1, 0])) == pytest.approx(-0.668431717)
    assert abs(s0[0, 1]) == pytest.approx(0.99993674)  # S12
    assert abs(s0[1, 1]) == pytest.approx(7.51685852e-05)


def test_formats_and_units(tmp_path):
    # Same S-matrix written in RI, MA and DB, frequencies in MHz.
    s11, s21 = 0.1 + 0.2j, 0.5 - 0.5j
    rows = {
        "RI": [s11.real, s11.imag, s21.real, s21.imag],
        "MA": [abs(s11), np.angle(s11, deg=True), abs(s21), np.angle(s21, deg=True)],
        "DB": [
            20 * np.log10(abs(s11)),
            np.angle(s11, deg=True),
            20 * np.log10(abs(s21)),
            np.angle(s21, deg=True),
        ],
    }
    for fmt, (a1, b1, a2, b2) in rows.items():
        a1, b1, a2, b2 = (float(v) for v in (a1, b1, a2, b2))
        p = tmp_path / f"t_{fmt}.s2p"
        p.write_text(
            f"! test\n# MHz S {fmt} R 75\n"
            f"100 {a1!r} {b1!r} {a2!r} {b2!r} {a2!r} {b2!r} {a1!r} {b1!r} ! inline comment\n"
            f"200 {a1!r} {b1!r} {a2!r} {b2!r} {a2!r} {b2!r} {a1!r} {b1!r}\n"
        )
        ts = read_touchstone(p)
        np.testing.assert_allclose(ts.freq_hz, [100e6, 200e6])
        np.testing.assert_allclose(ts.s[0], [[s11, s21], [s21, s11]], atol=1e-12)
        assert ts.z0_ohm == 75


def test_four_port_row_major_wrapped(tmp_path):
    # 3+ ports: row by row, wrapped over lines.
    s = (np.arange(16) + 1j * np.arange(16)).reshape(4, 4)
    lines = ["# Hz S RI R 50"]
    for row_no, row in enumerate(s):
        nums = " ".join(f"{v.real} {v.imag}" for v in row)
        lines.append(("1e9 " if row_no == 0 else "    ") + nums)
    p = tmp_path / "x.s4p"
    p.write_text("\n".join(lines) + "\n")
    ts = read_touchstone(p)
    np.testing.assert_array_equal(ts.s[0], s)
    assert ts.freq_hz[0] == 1e9


def test_one_port_defaults(tmp_path):
    # No option line: Touchstone defaults GHz, S, MA, 50 ohm.
    p = tmp_path / "x.s1p"
    p.write_text("1 0.5 90\n2 0.25 -90\n")
    ts = read_touchstone(p)
    np.testing.assert_allclose(ts.freq_hz, [1e9, 2e9])
    np.testing.assert_allclose(ts.s[:, 0, 0], [0.5j, -0.25j], atol=1e-15)
    assert ts.z0_ohm == 50


@pytest.mark.parametrize(
    ("name", "text", "msg"),
    [
        ("x.txt", "1 0 0\n", "number of ports"),
        ("x.s1p", "# GHz Y MA R 50\n1 0 0\n", "only S-parameters"),
        ("x.s2p", "1 0 0 0 0\n", "do not split"),
        ("x.s1p", "[Version] 2.0\n", "Touchstone 2"),
        ("x.s1p", "2 0 0\n1 0 0\n", "strictly increasing"),
    ],
)
def test_errors(tmp_path, name, text, msg):
    p = tmp_path / name
    p.write_text(text)
    with pytest.raises(ValueError, match=msg):
        read_touchstone(p)
