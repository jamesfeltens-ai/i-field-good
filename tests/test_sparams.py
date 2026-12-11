import numpy as np
import pytest

from i_field_good.sparams import group_delay, nearest_freq_index, phase_deg, s_ij, to_db
from i_field_good.sweep import SweepDataset

C0 = 299_792_458.0


def test_db():
    np.testing.assert_allclose(to_db(np.array([1.0, 0.1, 1j])), [0.0, -20.0, 0.0])
    assert to_db(np.array([0.0]))[0] == -np.inf
    assert np.isnan(to_db(np.array([np.nan + 0j]))[0])


def test_phase_wrap_and_unwrap():
    f = np.linspace(1e9, 2e9, 201)
    s = np.exp(-1j * 2 * np.pi * f * 5e-9)  # many turns
    wrapped = phase_deg(s, freq_axis=-1)
    assert wrapped.min() >= -180 and wrapped.max() <= 180
    unwrapped = phase_deg(s, unwrap=True, freq_axis=-1)
    np.testing.assert_allclose(np.diff(unwrapped), -360 * 5e-9 * np.diff(f), rtol=1e-9)


def test_group_delay_of_pure_delay():
    f = np.linspace(1e9, 10e9, 500)
    tau = 123e-12
    s = np.exp(-1j * 2 * np.pi * f * tau)
    np.testing.assert_allclose(group_delay(f, s, freq_axis=-1), tau, rtol=1e-9)


def test_s_ij():
    s = np.arange(8).reshape(2, 2, 2)
    np.testing.assert_array_equal(s_ij(s, 2, 1), [2, 6])
    with pytest.raises(ValueError, match="S31"):
        s_ij(s, 3, 1)


def test_waveguide_group_delay_matches_te10_theory(sweep1d):
    # 10 mm of rectangular guide, a = 3.75 mm: tau = L / (c * sqrt(1 - (fc/f)^2)).
    ds = SweepDataset.open(sweep1d)
    cube = ds.sparams()
    tau = group_delay(cube.freq_hz, cube.s)
    k = nearest_freq_index(cube.freq_hz, 60e9)
    f = cube.freq_hz[k]
    fc = C0 / (2 * 3.75e-3)
    expected = 10e-3 / (C0 * np.sqrt(1 - (fc / f) ** 2))
    assert s_ij(tau, 2, 1)[0, k] == pytest.approx(expected, rel=0.01)
