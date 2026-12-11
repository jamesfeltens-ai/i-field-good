import math

import numpy as np
import pytest

from i_field_good.plot import (
    Mapping,
    display_decimals,
    format_tick,
    freq_window,
    nearest_index,
    nice_limits,
    nice_step,
    run_label,
    split_at_jumps,
    ticks,
    trace,
    value_at,
    visible_polyline,
    y_limits,
)
from i_field_good.sparams import nearest_freq_index
from i_field_good.sweep import SweepDataset


@pytest.mark.parametrize(
    ("span", "step"),
    [(20e9, 5e9), (100, 20), (1, 0.2), (0.003, 0.001), (360, 100), (7, 2)],
)
def test_nice_step(span, step):
    assert nice_step(span) == pytest.approx(step)


def test_nice_limits_cover_data():
    lo, hi, step = nice_limits(-63.2, -38.7)
    assert lo <= -63.2 and hi >= -38.7
    assert lo / step == pytest.approx(round(lo / step))
    np.testing.assert_allclose(ticks(lo, hi, step), np.arange(lo, hi + step / 2, step))


def test_flat_data_gets_min_span():
    # |S21| of a lossless guide: all values within a few mdB of 0.
    lo, hi, _ = nice_limits(-0.003, 0.0, min_span=1.0)
    assert hi - lo >= 1.0
    assert lo <= -0.003 and hi >= 0.0


def test_y_limits_phase_wrapped_is_fixed():
    assert y_limits([np.array([10.0, 20.0])], "PHASE") == (-180.0, 180.0, 90.0)


def test_y_limits_ignore_nan_and_inf():
    lo, hi, _ = y_limits([np.array([np.nan, -20.0, -np.inf, -10.0])], "DB")
    assert lo <= -20 and hi >= -10 and math.isfinite(lo)


@pytest.mark.parametrize(
    ("v", "step", "text"),
    [(50e9 / 1e9, 5, "50"), (-0.5, 0.5, "-0.5"), (2.5, 2.5, "2.5"), (-1e-17, 0.2, "0")],
)
def test_format_tick(v, step, text):
    assert format_tick(v, step) == text


def test_mapping_roundtrip():
    m = Mapping(50.0, 70.0, 100.0, 500.0)
    assert m.to_px(60.0) == pytest.approx(300.0)
    assert m.to_data(300.0) == pytest.approx(60.0)
    flipped = Mapping(-180.0, 180.0, 400.0, 0.0)  # y grows downward
    assert flipped.to_px(180.0) == pytest.approx(0.0)


def test_value_at():
    x = np.array([0.0, 1.0, 2.0])
    y = np.array([0.0, 10.0, 0.0])
    assert value_at(x, y, 0.5) == 5.0
    assert math.isnan(value_at(x, y, 3.0))


def test_visible_polyline_splits_at_nan():
    x = np.arange(7.0)
    y = np.array([0, 1, np.nan, 3, 4, 5, np.nan])
    pieces = visible_polyline(x, y)
    assert [len(p) for p in pieces] == [2, 3]


def test_run_label():
    assert run_label(["a", "b"], [3.76, 1.88]) == "a=3.76, b=1.88"


def test_trace_on_real_data(sweep2d):
    cube = SweepDataset.open(sweep2d).sparams()
    k = nearest_freq_index(cube.freq_hz, 60e9)
    db = trace(cube.s, (0, 2), 2, 1, "DB")
    assert db[k] == pytest.approx(-35.57, abs=0.01)
    ph = trace(cube.s, (0, 0), 2, 1, "PHASE")
    assert ph.min() >= -180 and ph.max() <= 180
    unwrapped = trace(cube.s, (0, 0), 2, 1, "PHASE", unwrap=True)
    assert np.all(np.abs(np.diff(unwrapped)) < 180)
    with pytest.raises(ValueError):
        trace(cube.s, (0, 0), 2, 1, "GROUP")


def test_split_at_jumps():
    x = np.arange(6.0)
    y = np.array([150.0, 170.0, -170.0, -150.0, -130.0, np.nan])
    pieces = split_at_jumps(x, y, 180.0)
    assert [list(p[0]) for p in pieces] == [[0.0, 1.0], [2.0, 3.0, 4.0, 5.0]]


def test_freq_window():
    f = np.array([50.0, 55.0, 60.0, 65.0, 70.0])
    assert f[freq_window(f, 54.0, 65.0)].tolist() == [55.0, 60.0, 65.0]
    assert f[freq_window(f, 0.0, 100.0)].tolist() == f.tolist()


def test_nearest_index():
    v = np.array([3.76, 5.64, 7.52])
    assert nearest_index(v, 6.0) == 1
    assert nearest_index(v, -100.0) == 0
    assert nearest_index(v, 7.0) == 2


def test_display_decimals():
    assert display_decimals(np.array([3.75, 3.755, 3.76])) == 3
    assert display_decimals(np.array([1.0, 2.0])) == 2
    assert display_decimals(np.array([1 / 3])) == 6
