"""Smoke tests of the Blender add-on with Blender as a Python module (``pip install bpy``).

Skipped when bpy is not installed (e.g. in CI). Drawing is tested with recording
stand-ins for gpu/blf, because background Blender has no GPU.
"""

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

bpy = pytest.importorskip("bpy")

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data"


@pytest.fixture(scope="module")
def addon():
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_addon

    staged = build_addon.stage(ROOT / "build" / "test_addon" / "i_field_good")
    name = "ifg_test_addon"
    spec = importlib.util.spec_from_file_location(
        name, staged / "__init__.py", submodule_search_locations=[str(staged)]
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    mod.register()
    yield mod
    mod.unregister()


@pytest.fixture
def settings(addon):
    s = bpy.context.scene.ifg
    s.dataset_path = str(DATA / "waveguide_sweep_4")
    yield s
    s.pinned.clear()
    s.markers.clear()
    s.plots.clear()
    s.dataset_path = ""


def test_dataset_fills_axes(addon, settings):
    assert [a.name for a in settings.axes] == ["a", "b"]
    settings.axes[1].index = 2
    assert addon.props.current_index(settings) == (0, 2)


def test_sliders_snap_to_sweep_values(addon, settings):
    assert addon.props.sliders_match(settings)
    rna = settings.bl_rna.properties
    assert (rna["sweep_0"].hard_min, rna["sweep_0"].hard_max) == pytest.approx((3.76, 7.52))
    assert rna["sweep_1"].name == "b"
    assert settings.sweep_0 == pytest.approx(3.76)
    settings.sweep_0 = 6.0  # between 5.64 and 7.52 -> 5.64
    assert settings.axes[0].index == 1
    assert settings.sweep_0 == pytest.approx(5.64)
    settings.sweep_1 = 100.0  # clamped to the range, then snapped
    assert addon.props.current_index(settings) == (1, 2)
    settings.sweep_1 = 3.76 - 0.94  # exactly one step down
    assert settings.axes[1].index == 1
    settings.sweep_0 = 5.64 + 0.5  # less than a step: stays
    assert settings.axes[0].index == 1


def test_bad_path_reports_error(addon):
    s = bpy.context.scene.ifg
    s.dataset_path = str(DATA / "does_not_exist")
    assert addon.state.loaded(s) is None
    assert "No manifest.json" in addon.state.load_error(s)
    assert len(s.axes) == 0
    s.dataset_path = ""


def test_pins_keep_their_colour(addon, settings):
    settings.axes[0].index = 1
    assert bpy.ops.ifg.pin_run() == {"FINISHED"}
    settings.axes[0].index = 2
    bpy.ops.ifg.pin_run()
    assert [(p.key, p.label, p.color) for p in settings.pinned] == [
        ("1,0", "a=5.64, b=1.88", 1),
        ("2,0", "a=7.52, b=1.88", 2),
    ]
    assert bpy.ops.ifg.pin_run() == {"CANCELLED"}  # already pinned
    bpy.ops.ifg.unpin_run(index=0)
    settings.axes[0].index = 0
    bpy.ops.ifg.pin_run()
    # slot 1 is free again, but the next new pin continues the cycle; slot 2 stays
    assert sorted(p.color for p in settings.pinned) == [2, 3]


def test_markers_snap_to_samples(addon, settings):
    bpy.ops.ifg.add_marker(freq_ghz=60.013)
    assert settings.markers[0].freq_ghz == pytest.approx(60.02)
    bpy.ops.ifg.remove_marker(index=0)
    assert len(settings.markers) == 0


def test_reload_keeps_selection(addon, settings):
    settings.axes[0].index = 2
    bpy.ops.ifg.pin_run()
    assert bpy.ops.ifg.reload_dataset() == {"FINISHED"}
    assert addon.props.current_index(settings) == (2, 0)
    assert len(settings.pinned) == 1


class _Recorder:
    """Stands in for gpu, blf and batch_for_shader; records what would be drawn."""

    def __init__(self):
        self.texts, self.line_draws = [], 0
        rec = self

        class Shader:
            def uniform_float(self, *a):
                pass

        class Batch:
            def __init__(self, prim, content):
                self.prim, self.content = prim, content

            def draw(self, shader):
                if self.prim in {"LINE_STRIP", "LINES"}:
                    rec.line_draws += 1

        self.gpu = SimpleNamespace(
            shader=SimpleNamespace(from_builtin=lambda name: Shader()),
            state=SimpleNamespace(viewport_get=lambda: (0, 0, 800, 600), blend_set=lambda *a: None),
        )
        self.batch_for_shader = lambda sh, prim, content, indices=None: Batch(prim, content)
        self.blf = SimpleNamespace(
            ROTATION=1,
            size=lambda *a: None,
            dimensions=lambda f, t: (7.0 * len(t), 10.0),
            enable=lambda *a: None,
            disable=lambda *a: None,
            rotation=lambda *a: None,
            position=lambda *a: None,
            color=lambda *a: None,
            draw=lambda f, t: rec.texts.append(t),
        )


def _draw(addon, settings, plot, monkeypatch, hover=None):
    rec = _Recorder()
    draw = addon.plots.draw
    monkeypatch.setattr(draw, "gpu", rec.gpu)
    monkeypatch.setattr(draw, "blf", rec.blf)
    monkeypatch.setattr(draw, "batch_for_shader", rec.batch_for_shader)
    area = SimpleNamespace(as_pointer=lambda: 4242)
    if hover:
        addon.state.rt.hover[4242] = hover
    ctx = SimpleNamespace(
        region=SimpleNamespace(width=800, height=600),
        area=area,
        preferences=SimpleNamespace(system=SimpleNamespace(ui_scale=1.0)),
    )
    draw._draw(ctx, settings, plot)
    addon.state.rt.hover.pop(4242, None)
    return rec, addon.state.rt.panels[4242]


def test_draw_plot(addon, settings, monkeypatch):
    plot = addon.operators.plots._new_plot(settings, "2_1")
    assert plot.image is not None and plot.ports == (2, 1)
    settings.axes[0].index = 0
    settings.axes[1].index = 2  # the square guide, S21 = -35.6 dB at 60 GHz
    bpy.ops.ifg.add_marker(freq_ghz=60.0)
    rec, panels = _draw(addon, settings, plot, monkeypatch, hover=(400.0, 400.0))

    assert len(panels) == 2  # dB above, phase below
    top, bottom = panels
    assert top.y0 > bottom.y1
    assert top.f_lo_ghz == pytest.approx(50.0) and top.f_hi_ghz == pytest.approx(70.0)
    assert top.freq_at(top.x_of(60.0)) == pytest.approx(60.0)
    texts = set(rec.texts)
    assert {"S21", "|S21| (dB)", "Phase S21 (°)", "Frequency (GHz)"} <= texts
    assert "a=3.76, b=3.76  (selected)" in texts
    assert "-35.57 dB" in texts  # marker readout
    assert {"-180", "0", "180"} <= texts  # wrapped phase axis
    assert rec.line_draws > 10


def test_draw_without_dataset(addon, monkeypatch):
    s = bpy.context.scene.ifg
    plot = addon.operators.plots._new_plot(s, "1_1")
    rec, panels = _draw(addon, s, plot, monkeypatch)
    assert panels == []
    assert any("Open a dataset" in t for t in rec.texts)
    s.plots.clear()
