from pathlib import Path

import pytest

DATA = Path(__file__).parent / "data"


@pytest.fixture
def sweep1d() -> Path:
    """Real 1-D sweep: a = 3.75, 3.755, 3.76 mm (macro 0.1.1, no stl_length)."""
    return DATA / "waveguide_sweep_2"


@pytest.fixture
def sweep2d() -> Path:
    """Real 2-D sweep: a x b, 3 x 3 runs (macro 0.1.3)."""
    return DATA / "waveguide_sweep_4"
